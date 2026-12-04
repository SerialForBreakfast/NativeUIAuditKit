"""HCF670 Milestone 1: capture real-app TVBench screens under verified High Contrast Focus.

Safety guarantees:
1. Checks Simulator readiness (`can_run` and `ownership == clear`) before enabling HCF.
2. Uses TTR `aatv route hcf --desired hcf --mode ensure` on freshly launched `com.apple.TVSettings`,
   records `original_focus_style` and `profileEvidenceSHA256`, and disconnects `simulator remote`
   before running any `xcodebuild` AX capture.
3. Wraps all captures in `try ... finally:` that relaunches `com.apple.TVSettings`, reconnects
   `simulator remote`, restores `original_focus_style`, writes `profile-restoration.json`, and
   fails explicitly if restoration is unverified.
4. Builds a strictly blinded AX-draft review pack (`real_app_review554.prepare_ax`) containing zero
   model predictions or deterministic HCF proposals, while preserving before/after pairs and
   timestamps under `capture-v1/drafts/`.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import time
from typing import Callable

import ax_snapshot_drafts666 as ax_drafts
import real_app_review554 as review554
import research_queue as q


TTR_ROOT = Path(os.environ.get('NUIAK_TTR_ROOT', str(Path.home() / 'Developer/TVTestRig')))
AATV_CLI = (
    TTR_ROOT
    / '.local-work/hardening-n29/repaired/DerivedData/Build/Products/Debug/TVTestRig.app/Contents/Helpers/aatv'
)

DEFAULT_UDID = '9026ECA9-77DB-4AE6-8FE6-BB239E9571FA'
DEFAULT_DERIVED_DATA = q.ROOT / '.build/native-os-focus/DerivedData'
ALT_DERIVED_DATA = q.ROOT / '.build/native-os-focus-hcf670/DerivedData'
DEFAULT_OUT_ROOT = q.ROOT / 'reports/work/HCF670/capture-v1'
DEFAULT_REVIEW_DIR = q.ROOT / 'reports/work/HCF670/review-pack-v1'

FORBIDDEN_BLIND_KEYS = {
    'predictions',
    'hcf_outer_ring',
    'hcf_outer_ring670',
    'yolox',
    'score',
    'confidence',
    'detector',
}


def default_routes():
    """Return the 5-app real-app TVBench HCF capture routes (>= 35 layouts, >= 10 no_focus across >= 3 apps)."""
    specs = []

    def add(screen_id, bundle, app_slug, layout_family, route='', sweep='',
            no_return=False, menu_first=0, allow_unsettled=False,
            terminate_before=True, sleep_before=0.0, candidate_no_focus=False,
            pick_deepest=False):
        specs.append({
            'screen_id': screen_id,
            'bundle': bundle,
            'app_slug': app_slug,
            'layout_family': layout_family,
            'route': route,
            'sweep': sweep,
            'no_return': bool(no_return),
            'menu_first': int(menu_first),
            'allow_unsettled': bool(allow_unsettled),
            'terminate_before': bool(terminate_before),
            'sleep_before': float(sleep_before),
            'candidate_no_focus': bool(candidate_no_focus),
            'pick_deepest': bool(pick_deepest),
        })

    # 1. HeadBoard (system Home) — never terminate HeadBoard; capture home + lower shelf rows
    add('hcf670-hb-home', 'com.apple.HeadBoard', 'HeadBoard', 'hb-top-dock',
        route='', sweep='down:2,right:2', terminate_before=False)
    add('hcf670-hb-shelf', 'com.apple.HeadBoard', 'HeadBoard', 'hb-lower-shelf',
        route='', sweep='down:4,right:2', terminate_before=False, pick_deepest=True)

    # 2. TVSettings (read-only settings navigation; never modifies Display/Focus Style)
    for sid, fam, route, sweep in [
        ('hcf670-tvs-root', 'settings-root', '', 'down:3'),
        ('hcf670-tvs-general', 'settings-general', 'General', 'down:3'),
        ('hcf670-tvs-a11y', 'settings-accessibility', 'Accessibility', 'down:3'),
        ('hcf670-tvs-motion', 'settings-motion', 'Accessibility|Motion', 'down:2'),
        ('hcf670-tvs-video', 'settings-video-audio', 'Video and Audio', 'down:3'),
        ('hcf670-tvs-network', 'settings-network', 'Network', 'down:2'),
        ('hcf670-tvs-apps', 'settings-apps', 'Apps', 'down:3'),
        ('hcf670-tvs-screensaver', 'settings-screensaver', 'Screen Saver', 'down:2'),
        ('hcf670-tvs-system', 'settings-system', 'System', 'down:3'),
        ('hcf670-tvs-remotes', 'settings-remotes', 'Remotes and Devices', 'down:2'),
    ]:
        add(sid, 'com.apple.TVSettings', 'TVSettings', fam, route=route, sweep=sweep)

    # 3. Swiftfin (controlled build connected to loopback Jellyfin)
    for sid, fam, route, sweep, mf in [
        ('hcf670-sf-home', 'sf-home', '', 'down:3', 0),
        ('hcf670-sf-latest', 'sf-latest-movies', 'Latest Movies', 'right:2', 0),
        ('hcf670-sf-movies', 'sf-movies-grid', 'Movies', 'down:2', 1),
        ('hcf670-sf-shows', 'sf-shows-grid', 'TV Shows', 'down:2', 1),
        ('hcf670-sf-media', 'sf-media-hub', 'Media', 'down:2', 1),
        ('hcf670-sf-search', 'sf-search', 'Search', '', 1),
        ('hcf670-sf-settings', 'sf-settings', 'Settings', 'down:3', 1),
        ('hcf670-sf-settings-adv', 'sf-settings-advanced', 'Settings|Advanced', 'down:2', 1),
        ('hcf670-sf-movie-detail', 'sf-movie-detail', 'Latest Movies|>select', 'down:3', 0),
        ('hcf670-sf-episode-detail', 'sf-episode-detail', 'TV Shows|>select|Season 1|>down|>select', '', 1),
    ]:
        add(sid, 'org.jellyfin.swiftfin', 'Swiftfin', fam, route=route, sweep=sweep, menu_first=mf)

    # Swiftfin candidate no_focus playback sequence
    add('hcf670-sf-playback-1', 'org.jellyfin.swiftfin', 'Swiftfin', 'sf-playback',
        route='Latest Movies|>select|Play', sweep='', no_return=True, allow_unsettled=True,
        terminate_before=True, candidate_no_focus=True)
    add('hcf670-sf-playback-mid', 'org.jellyfin.swiftfin', 'Swiftfin', 'sf-playback-mid',
        route='', sweep='', no_return=True, allow_unsettled=True,
        terminate_before=False, sleep_before=10.0, candidate_no_focus=True)
    add('hcf670-sf-playback-late', 'org.jellyfin.swiftfin', 'Swiftfin', 'sf-playback-late',
        route='', sweep='', no_return=True, allow_unsettled=True,
        terminate_before=False, sleep_before=12.0, candidate_no_focus=True)
    add('hcf670-sf-playback-show', 'org.jellyfin.swiftfin', 'Swiftfin', 'sf-playback-show',
        route='TV Shows|>select|Season 1|>down|>select|Play', sweep='', no_return=True, menu_first=1,
        allow_unsettled=True, terminate_before=True, candidate_no_focus=True)

    # 4. Plozz (controlled build connected to loopback Jellyfin)
    for sid, fam, route, sweep, mf in [
        ('hcf670-pz-home', 'pz-home', '', 'down:3', 0),
        ('hcf670-pz-movies', 'pz-movies-grid', 'Movies', 'down:2', 1),
        ('hcf670-pz-shows', 'pz-shows-grid', 'Shows', 'down:2', 1),
        ('hcf670-pz-collections', 'pz-collections', 'Collections', 'down:2', 1),
        ('hcf670-pz-libraries', 'pz-all-libraries', 'All Libraries', 'down:2', 1),
        ('hcf670-pz-livetv', 'pz-livetv', 'Live TV', 'down:2', 1),
        ('hcf670-pz-search', 'pz-search', 'Search', '', 1),
        ('hcf670-pz-settings', 'pz-settings', 'Settings', 'down:3', 1),
        ('hcf670-pz-settings-pb', 'pz-settings-playback', 'Settings|^Playback', '', 1),
        ('hcf670-pz-movie-detail', 'pz-movie-detail', 'Movies|>select', 'down:3', 1),
        ('hcf670-pz-show-detail', 'pz-show-detail', 'Shows|>select', 'down:3', 1),
    ]:
        add(sid, 'com.thatcube.Plozz', 'Plozz', fam, route=route, sweep=sweep, menu_first=mf)

    # Plozz candidate no_focus playback sequence
    add('hcf670-pz-playback-1', 'com.thatcube.Plozz', 'Plozz', 'pz-playback',
        route='Movies|^Playback Test Reel|Play', sweep='', no_return=True, menu_first=1,
        allow_unsettled=True, terminate_before=True, candidate_no_focus=True)
    add('hcf670-pz-playback-mid', 'com.thatcube.Plozz', 'Plozz', 'pz-playback-mid',
        route='', sweep='', no_return=True, allow_unsettled=True,
        terminate_before=False, sleep_before=10.0, candidate_no_focus=True)
    add('hcf670-pz-playback-late', 'com.thatcube.Plozz', 'Plozz', 'pz-playback-late',
        route='', sweep='', no_return=True, allow_unsettled=True,
        terminate_before=False, sleep_before=12.0, candidate_no_focus=True)
    add('hcf670-pz-playback-2', 'com.thatcube.Plozz', 'Plozz', 'pz-playback-movie',
        route='Movies|>select|Play', sweep='', no_return=True, menu_first=1,
        allow_unsettled=True, terminate_before=True, candidate_no_focus=True)

    # 5. Strimr (controlled build connected to loopback Jellyfin)
    for sid, fam, route, sweep in [
        ('hcf670-st-home', 'st-home', '', 'down:3'),
        ('hcf670-st-libraries', 'st-libraries', 'Libraries', 'down:2'),
        ('hcf670-st-search', 'st-search', 'Search', ''),
        ('hcf670-st-more', 'st-more', 'More', 'down:2'),
        ('hcf670-st-settings', 'st-settings', 'More|Settings', 'down:2'),
        ('hcf670-st-favorites', 'st-favorites', 'More|Favorites', ''),
        ('hcf670-st-movies-grid', 'st-movies-grid', 'Libraries|^Movies, ', 'down:2'),
        ('hcf670-st-shows-grid', 'st-shows-grid', 'Libraries|^Shows, ', 'down:2'),
        ('hcf670-st-movie-detail', 'st-movie-detail', 'Libraries|^Movies, |>select', 'down:3'),
        ('hcf670-st-show-detail', 'st-show-detail', 'Libraries|^Shows, |>select', 'down:3'),
    ]:
        add(sid, 'org.nuiak.rc561.strimr', 'Strimr', fam, route=route, sweep=sweep)

    # Strimr candidate no_focus playback sequence
    add('hcf670-st-playback-1', 'org.nuiak.rc561.strimr', 'Strimr', 'st-playback',
        route='Libraries|^Movies, |>select|Play', sweep='', no_return=True,
        allow_unsettled=True, terminate_before=True, candidate_no_focus=True)
    add('hcf670-st-playback-mid', 'org.nuiak.rc561.strimr', 'Strimr', 'st-playback-mid',
        route='', sweep='', no_return=True, allow_unsettled=True,
        terminate_before=False, sleep_before=10.0, candidate_no_focus=True)
    add('hcf670-st-playback-late', 'org.nuiak.rc561.strimr', 'Strimr', 'st-playback-late',
        route='', sweep='', no_return=True, allow_unsettled=True,
        terminate_before=False, sleep_before=12.0, candidate_no_focus=True)
    add('hcf670-st-playback-2', 'org.nuiak.rc561.strimr', 'Strimr', 'st-playback-show',
        route='Libraries|^Shows, |>select|Play', sweep='', no_return=True,
        allow_unsettled=True, terminate_before=True, candidate_no_focus=True)

    return specs


def _extract_aatv_payload(doc, action_label):
    q.require(isinstance(doc, dict) and doc.get('success') is True, f'{action_label}:{doc.get("error") if isinstance(doc, dict) else "invalid_json"}')
    data = doc.get('data') or {}
    q.require(bool(data), f'{action_label}:empty_data')
    return next(iter(data.values()))['_0']


def _find_focus_style_entry(record):
    for entry in (record or {}).get('entries') or []:
        choice = entry.get('choice') or {}
        if choice.get('setting') == 'focus_style':
            return entry
    return None


class AatvClient:
    """Thin wrapper over `aatv --project <TTR_ROOT> --json` preserving receipts."""

    def __init__(self, receipts_dir, ttr_root=TTR_ROOT, aatv_cli=AATV_CLI, udid=DEFAULT_UDID,
                 run_fn=subprocess.run, sleep_fn=time.sleep):
        self.receipts_dir = Path(receipts_dir)
        self.receipts_dir.mkdir(parents=True, exist_ok=True)
        self.ttr_root = Path(ttr_root)
        self.aatv_cli = Path(aatv_cli)
        self.udid = udid
        self.run_fn = run_fn
        self.sleep_fn = sleep_fn
        self.step = 0

    def call_raw(self, receipt_name, *args, timeout=180):
        self.step += 1
        cmd = [str(self.aatv_cli), '--project', str(self.ttr_root), '--json', *args]
        res = self.run_fn(cmd, capture_output=True, text=True, timeout=timeout, check=False)
        raw_text = res.stdout or ''
        try:
            doc = json.loads(raw_text)
        except json.JSONDecodeError as exc:
            raise ValueError(f'{receipt_name}:invalid_json:rc={res.returncode}:{res.stderr[:200]}') from exc
        receipt_path = self.receipts_dir / f'{receipt_name}.json'
        receipt_path.write_text(json.dumps(doc, indent=2, sort_keys=True) + '\n')
        detail = doc.get('error')
        if detail is None and isinstance(doc.get('data'), dict):
            first = next(iter(doc['data'].values()), {}).get('_0', {})
            rec = first.get('record') if isinstance(first, dict) else None
            if isinstance(rec, dict):
                detail = f"phase={rec.get('phase')} reason={rec.get('reason')}"
        q.require(res.returncode == 0, f'{receipt_name}:rc={res.returncode}:{detail}')
        payload = _extract_aatv_payload(doc, receipt_name)
        return payload, receipt_path

    def readiness(self, receipt_name='readiness'):
        payload, _ = self.call_raw(receipt_name, 'simulator', 'readiness', '--simulator-udid', self.udid, timeout=60)
        q.require(payload.get('can_run') is True, f'simulator_not_ready:{payload}')
        q.require(all(r.get('state') == 'clear' for r in payload.get('ownership', [])), f'simulator_ownership_blocked:{payload}')
        return payload

    def connect_remote(self, prefix='enable'):
        payload, _ = self.call_raw(f'{prefix}-remote-connect', 'simulator', 'remote', 'connect', '--simulator-udid', self.udid, timeout=90)
        session = payload['operationID']
        deadline = time.monotonic() + 90.0
        idx = 0
        while payload.get('state') != 'ready':
            q.require(payload.get('state') not in ('failed', 'uncertain', 'closed'), f'remote_connect_state:{payload.get("state")}')
            q.require(time.monotonic() < deadline, 'remote_connect_timeout')
            self.sleep_fn(1.0)
            idx += 1
            payload, _ = self.call_raw(f'{prefix}-remote-status-{idx:02d}', 'simulator', 'remote', 'status',
                                       '--simulator-udid', self.udid, '--session', session, timeout=60)
        return session

    def disconnect_remote(self, session, prefix='enable'):
        payload, _ = self.call_raw(f'{prefix}-remote-disconnect', 'simulator', 'remote', 'disconnect',
                                   '--simulator-udid', self.udid, '--session', session, timeout=60)
        deadline = time.monotonic() + 60.0
        idx = 0
        while payload.get('state') != 'closed':
            q.require(payload.get('state') not in ('failed', 'uncertain'), f'remote_disconnect_state:{payload.get("state")}')
            q.require(time.monotonic() < deadline, 'remote_disconnect_timeout')
            self.sleep_fn(0.5)
            idx += 1
            payload, _ = self.call_raw(f'{prefix}-remote-close-status-{idx:02d}', 'simulator', 'remote', 'status',
                                       '--simulator-udid', self.udid, '--session', session, timeout=60)
        return payload

    def config_inspect(self, session, profile='hcf', receipt_name='02-inspect-start'):
        return self.call_raw(
            receipt_name,
            'configuration', 'inspect',
            '--simulator-udid', self.udid,
            '--session', session,
            '--profile', profile,
            timeout=120,
        )

    def config_apply(self, session, operation_id, receipt_name='03-apply-start'):
        return self.call_raw(
            receipt_name,
            'configuration', 'apply',
            '--simulator-udid', self.udid,
            '--session', session,
            '--operation', operation_id,
            timeout=120,
        )

    def config_restore(self, session, operation_id, receipt_name='91-restore-start'):
        return self.call_raw(
            receipt_name,
            'configuration', 'restore',
            '--simulator-udid', self.udid,
            '--session', session,
            '--operation', operation_id,
            timeout=120,
        )

    def config_status(self, operation_id, receipt_name):
        return self.call_raw(
            receipt_name,
            'configuration', 'status',
            '--simulator-udid', self.udid,
            '--operation', operation_id,
            timeout=60,
        )

    def wait_config_settled(self, operation_id, prefix, expected_phase, timeout=180.0):
        deadline = time.monotonic() + timeout
        idx = 0
        while True:
            idx += 1
            payload, receipt_path = self.config_status(operation_id, f'{prefix}-status-{idx:02d}')
            record = payload.get('record') or {}
            phase = record.get('phase')
            if not payload.get('inFlight'):
                q.require(
                    phase == expected_phase,
                    f'{prefix}_unexpected_phase:{phase}!={expected_phase}:note={payload.get("note")}:reason={record.get("reason")}',
                )
                return payload, receipt_path
            q.require(phase not in ('blocked', 'restore_failed'), f'{prefix}_failed_phase:{phase}:reason={record.get("reason")}')
            q.require(time.monotonic() < deadline, f'{prefix}_timeout:phase={phase}')
            self.sleep_fn(1.0)


def terminate_tvsettings(udid=DEFAULT_UDID, run_fn=subprocess.run, sleep_fn=time.sleep):
    """Terminate com.apple.TVSettings so AccessibilityProfileService sees foreground=false and runs settings-activate."""
    run_fn(['xcrun', 'simctl', 'terminate', udid, 'com.apple.TVSettings'], capture_output=True, text=True, check=False, timeout=30)
    sleep_fn(0.5)


def run_routed_ax_capture(spec, xcresult_path, derived_data=DEFAULT_DERIVED_DATA, udid=DEFAULT_UDID,
                          run_fn=subprocess.run, sleep_fn=time.sleep):
    """Run one NativeOSFocusTests.testRoutedSnapshot capture into `xcresult_path`."""
    xcresult_path = Path(xcresult_path)
    xcresult_path.parent.mkdir(parents=True, exist_ok=True)
    bundle = spec['bundle']
    if spec.get('terminate_before', True):
        run_fn(['xcrun', 'simctl', 'terminate', udid, bundle], capture_output=True, text=True, check=False, timeout=30)
        sleep_fn(1.5)
        launch = run_fn(['xcrun', 'simctl', 'launch', udid, bundle], capture_output=True, text=True, check=False, timeout=30)
        q.require(launch.returncode == 0, f'launch_failed:{bundle}:{launch.stderr}')
        sleep_fn(4.0)
    if float(spec.get('sleep_before', 0.0)) > 0:
        sleep_fn(float(spec['sleep_before']))

    tmpdir = q.ROOT / '.build/native-os-focus/tmp'
    tmpdir.mkdir(parents=True, exist_ok=True)
    env = os.environ.copy()
    env.update({
        'TMPDIR': str(tmpdir),
        'TEST_RUNNER_AX_BUNDLE': bundle,
        'TEST_RUNNER_AX_SCREEN': spec['screen_id'],
        'TEST_RUNNER_AX_ROUTE': spec.get('route', ''),
        'TEST_RUNNER_AX_SWEEP': spec.get('sweep', ''),
        'TEST_RUNNER_AX_NO_RETURN': '1' if spec.get('no_return') else '0',
        'TEST_RUNNER_AX_MENU_FIRST': str(int(spec.get('menu_first', 0))),
        'TEST_RUNNER_AX_ALLOW_SELECT': spec.get('allow_select', ''),
        'TEST_RUNNER_AX_SECRET_FILE': spec.get('secret_file', ''),
        'TEST_RUNNER_AX_ALLOW_UNSETTLED': '1' if spec.get('allow_unsettled') else '0',
    })
    cmd = [
        'xcodebuild', 'test-without-building',
        '-project', str(q.ROOT / 'NativeOSFocus/NativeOSFocus.xcodeproj'),
        '-scheme', 'NativeOSFocus',
        '-destination', f'platform=tvOS Simulator,id={udid}',
        '-derivedDataPath', str(derived_data),
        '-only-testing:NativeOSFocusTests/NativeOSFocusTests/testRoutedSnapshot',
        '-parallel-testing-enabled', 'NO',
        '-test-timeouts-enabled', 'YES',
        '-maximum-test-execution-time-allowance', '120',
        '-resultBundlePath', str(xcresult_path),
        'CODE_SIGNING_ALLOWED=NO',
    ]
    t0 = time.monotonic()
    res = run_fn(cmd, capture_output=True, text=True, env=env, check=False, timeout=150)
    elapsed = round(time.monotonic() - t0, 2)
    combined = (res.stdout or '') + '\n' + (res.stderr or '')
    passed = res.returncode == 0 and ('TEST EXECUTE SUCCEEDED' in combined or 'Test Case' in combined and 'passed' in combined)
    err_lines = [line.strip() for line in combined.splitlines() if 'error:' in line or 'failed' in line.lower()]
    return {
        'screen_id': spec['screen_id'],
        'bundle': bundle,
        'app_slug': spec['app_slug'],
        'layout_family': spec['layout_family'],
        'passed': bool(passed),
        'returncode': res.returncode,
        'seconds': elapsed,
        'xcresult': str(xcresult_path),
        'error': err_lines[0][:240] if err_lines and not passed else None,
        'output_tail': '\n'.join(combined.splitlines()[-15:]),
    }


def _scan_forbidden_keys(obj, path=''):
    hits = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            cur = f'{path}.{k}' if path else k
            if k in FORBIDDEN_BLIND_KEYS:
                hits.append(cur)
            hits.extend(_scan_forbidden_keys(v, cur))
    elif isinstance(obj, list):
        for idx, item in enumerate(obj):
            hits.extend(_scan_forbidden_keys(item, f'{path}[{idx}]'))
    return hits


def verify_blind_review_pack(review_dir):
    """Assert that `review_dir` contains zero model predictions or deterministic HCF proposals."""
    review_dir = Path(review_dir)
    q.require(not (review_dir / 'hints').exists(), 'blindness_violation:hints_dir_present')
    found = []
    for json_path in sorted(review_dir.rglob('*.json')):
        rel = json_path.relative_to(review_dir).as_posix()
        data = q.load(json_path)
        for hit in _scan_forbidden_keys(data, rel):
            found.append(hit)
    q.require(not found, f'blindness_violation:forbidden_keys:{found[:5]}')
    return True


def _pick_representative_draft(draft_paths, candidate_no_focus=False, pick_deepest=False):
    """Choose 1 primary `.draft.json` from a route's exported drafts (plus distinct playback shots)."""
    docs = []
    for p in sorted(draft_paths):
        d = q.load(p)
        docs.append((Path(p), d))
    if not docs:
        return []
    if candidate_no_focus:
        # Preserve each distinct no_focus playback timestamp/frame within this route
        return docs
    if pick_deepest:
        for path, d in reversed(docs):
            if d.get('focus', {}).get('state') == 'focused':
                return [(path, d)]
        return [docs[-1]]
    # Prefer `-00.draft.json` if settled with a focused node, else first draft with focused node, else `-00`
    for path, d in docs:
        if path.name.endswith('-00.draft.json') and d.get('focus', {}).get('state') == 'focused':
            return [(path, d)]
    for path, d in docs:
        if d.get('focus', {}).get('state') == 'focused':
            return [(path, d)]
    return [docs[0]]


def build_review_pack(route_records, drafts_root, review_dir, profile_evidence_sha256,
                      focus_style='high_contrast', exclude_screen_ids=()):
    """Deduplicate captured drafts and build a blinded `prepare-ax` review pack at `review_dir`."""
    drafts_root = Path(drafts_root)
    review_dir = Path(review_dir)
    excluded = {s for s in (exclude_screen_ids or ()) if s}
    q.require(not review_dir.exists(), f'review_dir_exists:{review_dir}')
    q.require(bool(re.fullmatch(r'[0-9a-f]{64}', str(profile_evidence_sha256))), 'invalid_profile_evidence_sha256')

    seen_png = {}
    selected_paths = []
    enrichment = {}

    for rec in route_records:
        if not rec.get('passed') or rec['screen_id'] in excluded:
            continue
        screen_dir = drafts_root / rec['screen_id']
        if not screen_dir.is_dir():
            continue
        all_drafts = sorted(screen_dir.glob('*.draft.json'))
        if not all_drafts:
            continue
        # Record sibling before/after frames preserved on disk for temporal corroboration
        sibling_records = []
        for p in all_drafts:
            d = q.load(p)
            snap_path = p.with_name(p.name.removesuffix('.draft.json') + '.snapshot.json')
            snap = q.load(snap_path) if snap_path.is_file() else {}
            sibling_records.append({
                'screenID': d['screenID'],
                'draftPath': str(p.resolve()),
                'snapshotPath': str(snap_path.resolve()) if snap_path.is_file() else None,
                'imageSHA256': d['imageSHA256'],
                'focusState': d.get('focus', {}).get('state'),
                'inputsSent': d.get('inputsSent', snap.get('inputsSent')),
                'captureStartedAt': snap.get('captureStartedAt'),
                'captureEndedAt': snap.get('captureEndedAt'),
            })

        chosen = _pick_representative_draft(
            all_drafts,
            candidate_no_focus=rec.get('candidate_no_focus', False),
            pick_deepest=rec.get('pick_deepest', False),
        )
        for path, draft in chosen:
            sha = draft['imageSHA256']
            case_id = path.name.removesuffix('.draft.json')
            if sha in seen_png:
                continue
            seen_png[sha] = case_id
            selected_paths.append(path)
            enrichment[case_id] = {
                'focusStyle': focus_style,
                'profileEvidenceSHA256': profile_evidence_sha256,
                'appSlug': rec['app_slug'],
                'layoutFamily': rec['layout_family'],
                'captureSequence': rec['screen_id'],
                'candidateNoFocus': bool(rec.get('candidate_no_focus', False)),
                'route': rec.get('route', ''),
                'sweep': rec.get('sweep', ''),
                'beforeAfterPairIDs': [s['screenID'] for s in sibling_records],
                'sequenceFrames': sibling_records,
            }

    q.require(len(selected_paths) > 0, 'no_drafts_selected')
    cases = review554.prepare_ax(selected_paths, review_dir)
    for case in cases:
        cid = case['id']
        extra = enrichment[cid]
        case.update({
            'focusStyle': extra['focusStyle'],
            'profileEvidenceSHA256': extra['profileEvidenceSHA256'],
            'appSlug': extra['appSlug'],
            'layoutFamily': extra['layoutFamily'],
            'captureSequence': extra['captureSequence'],
            'candidateNoFocus': extra['candidateNoFocus'],
        })
        meta_path = review_dir / 'metadata' / f'{cid}.json'
        meta = q.load(meta_path)
        meta.update(extra)
        q.save(meta_path, meta, replace=True)

    cases_doc = q.load(review_dir / 'cases.json')
    cases_doc['cases'] = cases
    cases_doc['focusStyle'] = focus_style
    cases_doc['profileEvidenceSHA256'] = profile_evidence_sha256
    cases_doc['note'] = 'Blinded HCF passive AX drafts only. Human review required. Zero model predictions or deterministic HCF proposals.'
    q.save(review_dir / 'cases.json', cases_doc, replace=True)
    verify_blind_review_pack(review_dir)
    return cases


def capture_hcf_benchmark(
    out_root=DEFAULT_OUT_ROOT,
    review_dir=DEFAULT_REVIEW_DIR,
    udid=DEFAULT_UDID,
    derived_data=DEFAULT_DERIVED_DATA,
    ttr_root=TTR_ROOT,
    aatv_cli=AATV_CLI,
    routes=None,
    min_layouts=30,
    min_nofocus_candidates=10,
    exclude_screen_ids=(),
    run_fn=subprocess.run,
    sleep_fn=time.sleep,
    export_fn=ax_drafts.export,
    skip_capture=False,
):
    """Enable HCF on Simulator, capture routed real-app screens, always restore focus style, and build blinded review pack."""
    out_root = Path(out_root)
    review_dir = Path(review_dir)
    receipts_dir = out_root / 'receipts'
    xcresults_dir = out_root / 'xcresults'
    drafts_dir = out_root / 'drafts'
    for d in (out_root, receipts_dir, xcresults_dir, drafts_dir):
        d.mkdir(parents=True, exist_ok=True)

    routes = default_routes() if routes is None else list(routes)
    client = AatvClient(
        receipts_dir=receipts_dir,
        ttr_root=ttr_root,
        aatv_cli=aatv_cli,
        udid=udid,
        run_fn=run_fn,
        sleep_fn=sleep_fn,
    )

    if skip_capture:
        restoration = q.load(out_root / 'profile-restoration.json')
        manifest = q.load(out_root / 'capture-manifest.json')
        cases = build_review_pack(
            manifest['routes'],
            drafts_dir,
            review_dir,
            profile_evidence_sha256=restoration['profileEvidenceSHA256'],
            exclude_screen_ids=exclude_screen_ids,
        )
        nofocus_apps = {c['appSlug'] for c in cases if c.get('candidateNoFocus')}
        nofocus_count = sum(1 for c in cases if c.get('candidateNoFocus'))
        q.require(len(cases) >= min_layouts, f'insufficient_layouts:{len(cases)}<{min_layouts}')
        if min_nofocus_candidates > 0:
            q.require(nofocus_count >= min_nofocus_candidates, f'insufficient_nofocus_candidates:{nofocus_count}<{min_nofocus_candidates}')
            q.require(len(nofocus_apps) >= min(3, max(1, len({c["appSlug"] for c in cases}))), f'insufficient_nofocus_apps:{sorted(nofocus_apps)}')
        return {'manifest': manifest, 'restoration': restoration, 'cases': cases}

    client.readiness('00-readiness')
    terminate_tvsettings(udid=udid, run_fn=run_fn, sleep_fn=sleep_fn)

    operation_id = None
    apply_attempted = False
    apply_receipt_path = None
    original_focus_style = 'standard'
    profile_evidence_sha256 = None
    route_records = []
    capture_error = None
    last_playback_bundle = None
    try:
        enable_session = client.connect_remote(prefix='01-enable')
        try:
            init_payload, _ = client.config_inspect(enable_session)
            operation_id = init_payload['record']['id']
            inspected_payload, _ = client.wait_config_settled(operation_id, prefix='02-inspect', expected_phase='prepared')
            inspected_record = inspected_payload.get('record') or {}
            q.require(inspected_record.get('phase') == 'prepared', f'hcf_inspect_unverified:{inspected_payload}')
            inspected_entry = _find_focus_style_entry(inspected_record)
            if inspected_entry and inspected_entry.get('original') in ('standard', 'high_contrast'):
                original_focus_style = inspected_entry['original']
            apply_attempted = True
            client.config_apply(enable_session, operation_id)
            applied_payload, apply_receipt_path = client.wait_config_settled(operation_id, prefix='03-apply', expected_phase='active')
        finally:
            client.disconnect_remote(enable_session, prefix='04-enable')

        applied_record = applied_payload.get('record') or {}
        focus_entry = _find_focus_style_entry(applied_record)
        q.require(
            applied_record.get('phase') == 'active'
            and focus_entry is not None
            and focus_entry.get('effective') == 'high_contrast'
            and focus_entry.get('original') in ('standard', 'high_contrast'),
            f'hcf_apply_unverified:{applied_record}',
        )
        original_focus_style = focus_entry['original']
        profile_evidence_sha256 = hashlib.sha256(apply_receipt_path.read_bytes()).hexdigest()

        for idx, spec in enumerate(routes, start=1):
            sid = spec['screen_id']
            xcresult_path = xcresults_dir / f'{sid}.xcresult'
            route_drafts_dir = drafts_dir / sid
            print(f'[capture {idx}/{len(routes)}] {sid} ({spec["app_slug"]})', flush=True)
            if spec.get('terminate_before', True) and last_playback_bundle and last_playback_bundle != spec['bundle']:
                run_fn(['xcrun', 'simctl', 'terminate', udid, last_playback_bundle],
                       capture_output=True, text=True, check=False, timeout=30)
                last_playback_bundle = None
            if spec.get('candidate_no_focus'):
                last_playback_bundle = spec['bundle']
            rec = run_routed_ax_capture(
                spec,
                xcresult_path=xcresult_path,
                derived_data=derived_data,
                udid=udid,
                run_fn=run_fn,
                sleep_fn=sleep_fn,
            )
            rec.update({
                'route': spec.get('route', ''),
                'sweep': spec.get('sweep', ''),
                'candidate_no_focus': bool(spec.get('candidate_no_focus', False)),
                'pick_deepest': bool(spec.get('pick_deepest', False)),
            })
            if rec['passed'] and xcresult_path.exists():
                exported = export_fn(xcresult_path, route_drafts_dir)
                rec['exported'] = exported
            else:
                rec['exported'] = []
            print(f'  -> passed={rec["passed"]} ({rec["seconds"]}s) frames={len(rec["exported"])} err={rec.get("error")}', flush=True)
            route_records.append(rec)
        if last_playback_bundle:
            run_fn(['xcrun', 'simctl', 'terminate', udid, last_playback_bundle],
                   capture_output=True, text=True, check=False, timeout=30)
    except BaseException as exc:
        capture_error = f'{type(exc).__name__}:{exc}'
        raise
    finally:
        restoration_doc = {
            'udid': udid,
            'operationID': operation_id,
            'originalFocusStyle': original_focus_style,
            'targetFocusStyle': 'high_contrast',
            'enableReceiptPath': str(apply_receipt_path) if apply_receipt_path else None,
            'profileEvidenceSHA256': profile_evidence_sha256,
            'restoreReceiptPath': None,
            'restoredObserved': None,
            'restoredPhase': None,
            'pending': None,
            'restoredVerified': False,
            'restoredAtUTC': datetime.now(timezone.utc).isoformat(),
            'captureError': capture_error,
        }
        if apply_attempted and operation_id is not None:
            restore_session = None
            restore_exc = None
            try:
                terminate_tvsettings(udid=udid, run_fn=run_fn, sleep_fn=sleep_fn)
                restore_session = client.connect_remote(prefix='90-restore')
                try:
                    client.config_restore(restore_session, operation_id)
                    restored_payload, restore_receipt_path = client.wait_config_settled(
                        operation_id, prefix='91-restore', expected_phase='restored'
                    )
                finally:
                    try:
                        client.disconnect_remote(restore_session, prefix='93-restore')
                    except BaseException as exc:
                        restoration_doc['disconnectError'] = f'{type(exc).__name__}:{exc}'

                restored_record = restored_payload.get('record') or {}
                restored_entry = _find_focus_style_entry(restored_record)
                restored_observed = restored_entry.get('effective') if restored_entry else None
                pending = restored_payload.get('pending')
                restoration_doc['restoreReceiptPath'] = str(restore_receipt_path)
                restoration_doc['restoredObserved'] = restored_observed
                restoration_doc['restoredPhase'] = restored_record.get('phase')
                restoration_doc['pending'] = pending
                restoration_doc['restoredVerified'] = bool(
                    restored_record.get('phase') == 'restored'
                    and restored_observed == original_focus_style
                    and not pending
                )
            except BaseException as exc:
                restore_exc = exc
                restoration_doc['restorationError'] = f'{type(exc).__name__}:{exc}'
            finally:
                q.save(out_root / 'profile-restoration.json', restoration_doc, replace=True)

            if restore_exc is not None:
                raise restore_exc
            q.require(restoration_doc['restoredVerified'], f'hcf_restore_unverified:{restoration_doc}')

    manifest = {
        'version': 'tvbench-hcf-capture-manifest-v1',
        'udid': udid,
        'focusStyle': 'high_contrast',
        'originalFocusStyle': original_focus_style,
        'profileEvidenceSHA256': profile_evidence_sha256,
        'routesAttempted': len(route_records),
        'routesPassed': sum(1 for r in route_records if r.get('passed')),
        'routes': route_records,
    }
    q.save(out_root / 'capture-manifest.json', manifest, replace=True)

    cases = build_review_pack(
        route_records,
        drafts_dir,
        review_dir,
        profile_evidence_sha256=profile_evidence_sha256,
        focus_style='high_contrast',
        exclude_screen_ids=exclude_screen_ids,
    )
    nofocus_apps = {c['appSlug'] for c in cases if c.get('candidateNoFocus')}
    nofocus_count = sum(1 for c in cases if c.get('candidateNoFocus'))
    q.require(len(cases) >= min_layouts, f'insufficient_layouts:{len(cases)}<{min_layouts}')
    if min_nofocus_candidates > 0:
        q.require(nofocus_count >= min_nofocus_candidates, f'insufficient_nofocus_candidates:{nofocus_count}<{min_nofocus_candidates}')
        q.require(len(nofocus_apps) >= min(3, max(1, len({c["appSlug"] for c in cases}))), f'insufficient_nofocus_apps:{sorted(nofocus_apps)}')
    return {'manifest': manifest, 'restoration': restoration_doc, 'cases': cases}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--out-root', type=Path, default=DEFAULT_OUT_ROOT)
    parser.add_argument('--review-dir', type=Path, default=DEFAULT_REVIEW_DIR)
    parser.add_argument('--udid', default=DEFAULT_UDID)
    parser.add_argument('--derived-data', type=Path, default=DEFAULT_DERIVED_DATA)
    parser.add_argument('--min-layouts', type=int, default=30)
    parser.add_argument('--min-nofocus-candidates', type=int, default=10)
    parser.add_argument('--exclude-screen-ids', default='', help='Comma-separated route screen_ids to exclude when building review-pack.')
    parser.add_argument('--skip-capture', action='store_true', help='Only rebuild the blinded review pack from an existing capture manifest.')
    args = parser.parse_args()
    excluded = tuple(s.strip() for s in args.exclude_screen_ids.split(',') if s.strip())
    result = capture_hcf_benchmark(
        out_root=args.out_root,
        review_dir=args.review_dir,
        udid=args.udid,
        derived_data=args.derived_data,
        min_layouts=args.min_layouts,
        min_nofocus_candidates=args.min_nofocus_candidates,
        exclude_screen_ids=excluded,
        skip_capture=args.skip_capture,
    )
    print(json.dumps({
        'cases': len(result['cases']),
        'candidateNoFocus': sum(1 for c in result['cases'] if c.get('candidateNoFocus')),
        'apps': sorted({c['appSlug'] for c in result['cases']}),
        'restoredObserved': result['restoration']['restoredObserved'],
        'restoredVerified': result['restoration']['restoredVerified'],
    }, indent=2))


if __name__ == '__main__':
    main()
