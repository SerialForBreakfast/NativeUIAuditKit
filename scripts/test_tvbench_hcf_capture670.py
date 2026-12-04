"""Unit tests for HCF670 real-app capture orchestration, restoration safety, and blinded review pack."""
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

from PIL import Image

import framework_projection604 as fp
import tvbench_hcf_capture670 as cap


def _aatv_reply(key, payload, success=True, error=None):
    return json.dumps({
        'success': success,
        'error': error,
        'data': {key: {'_0': payload}},
    })


def _make_fake_draft(draft_dir: Path, stem: str, screen_id: str, bundle: str, focus_state='focused',
                     inputs_sent=0, started=100.0, ended=101.0, color=(20, 40, 60)):
    draft_dir.mkdir(parents=True, exist_ok=True)
    png_path = draft_dir / f'{stem}.png'
    Image.new('RGB', (320, 180), color).save(png_path)
    sha = hashlib.sha256(png_path.read_bytes()).hexdigest()
    snap = {
        'version': 'tvos-ax-snapshot-v1',
        'bundleIdentifier': bundle,
        'captureOwnerBundleIdentifier': bundle,
        'annotationScope': 'application',
        'screenID': screen_id,
        'pngSHA256': sha,
        'pixelDimensions': [320, 180],
        'viewportPoints': [0.0, 0.0, 320.0, 180.0],
        'captureStartedAt': started,
        'captureEndedAt': ended,
        'settled': True,
        'focusState': 'focused' if focus_state == 'focused' else 'none_observed',
        'nodes': [],
        'inputsSent': inputs_sent,
    }
    draft = {
        'version': 'tvbench-ax-draft-v1',
        'imageSHA256': sha,
        'width': 320,
        'height': 180,
        'bundleIdentifier': bundle,
        'screenID': screen_id,
        'settled': True,
        'inputsSent': inputs_sent,
        'annotationScope': 'application',
        'captureOwnerBundleIdentifier': bundle,
        'complete': False,
        'classes': fp.tvos_classes(),
        'objects': [
            {
                'id': 'ax-000',
                'node': 0,
                'box': [20, 20, 80, 40],
                'class': 'button',
                'roleSource': 'ax_element_type',
                'axKind': 9,
                'axIdentifier': 'btn',
                'axLabel': 'Play',
                'enabled': True,
                'selected': False,
                'parentObject': None,
                'visibility': 'visible',
                'clippedByScreen': False,
                'hasDisclosure': False,
            }
        ],
        'ownedContent': [],
        'focus': (
            {'state': 'focused', 'objectId': 'ax-000', 'box': [20, 20, 80, 40], 'source': 'xcuitest_hasFocus', 'observed': 'focused'}
            if focus_state == 'focused'
            else {'state': 'unknown', 'source': 'xcuitest_hasFocus', 'observed': 'none_observed'}
        ),
        'review': {'status': 'draft', 'reviewer': None, 'note': 'draft'},
    }
    (draft_dir / f'{stem}.snapshot.json').write_text(json.dumps(snap))
    (draft_dir / f'{stem}.draft.json').write_text(json.dumps(draft))
    return draft_dir / f'{stem}.draft.json'


class TvbenchHcfCapture670Test(unittest.TestCase):
    def _mock_harness(self, events, fail_on_screen=None):
        state = {
            'session_seq': 0,
            'remote_open': False,
            'op_id': 'op-hcf670-1',
            'phase': 'none',
            'effective': 'standard',
            'polls_remaining': 0,
        }

        def _record_payload():
            return {
                'id': state['op_id'],
                'phase': state['phase'],
                'entries': [
                    {
                        'choice': {'setting': 'focus_style', 'value': 'high_contrast'},
                        'original': 'standard',
                        'effective': state['effective'],
                        'mutation': 'required' if state['effective'] == 'high_contrast' else 'restored',
                    }
                ],
            }

        def run_fn(cmd, **kwargs):
            cmd_str = [str(c) for c in cmd]
            if Path(cmd_str[0]).name == 'aatv':
                events.append(('aatv', cmd_str[4:]))
                sub = tuple(cmd_str[4:6])
                if sub == ('simulator', 'readiness'):
                    return subprocess.CompletedProcess(
                        cmd, 0,
                        _aatv_reply('readiness', {'can_run': True, 'ownership': [{'state': 'clear'}]}),
                        '',
                    )
                if sub == ('simulator', 'remote'):
                    act = cmd_str[6]
                    if act == 'connect':
                        state['session_seq'] += 1
                        state['remote_open'] = True
                        return subprocess.CompletedProcess(
                            cmd, 0,
                            _aatv_reply('remote', {'operationID': f'sess-{state["session_seq"]}', 'state': 'ready'}),
                            '',
                        )
                    if act == 'disconnect':
                        state['remote_open'] = False
                        sess = cmd_str[cmd_str.index('--session') + 1]
                        return subprocess.CompletedProcess(
                            cmd, 0,
                            _aatv_reply('remote', {'operationID': sess, 'state': 'closed'}),
                            '',
                        )
                if sub[0] == 'configuration':
                    verb = sub[1]
                    if verb == 'inspect':
                        state['phase'] = 'inspecting'
                        state['polls_remaining'] = 1
                        return subprocess.CompletedProcess(
                            cmd, 0,
                            _aatv_reply('configuration', {'record': _record_payload(), 'inFlight': True, 'pending': []}),
                            '',
                        )
                    if verb == 'apply':
                        state['phase'] = 'applying'
                        state['polls_remaining'] = 1
                        return subprocess.CompletedProcess(
                            cmd, 0,
                            _aatv_reply('configuration', {'record': _record_payload(), 'inFlight': True, 'pending': []}),
                            '',
                        )
                    if verb == 'restore':
                        state['phase'] = 'restoring'
                        state['polls_remaining'] = 1
                        return subprocess.CompletedProcess(
                            cmd, 0,
                            _aatv_reply('configuration', {'record': _record_payload(), 'inFlight': True, 'pending': [state['op_id']]}),
                            '',
                        )
                    if verb == 'status':
                        if state['polls_remaining'] > 0:
                            state['polls_remaining'] -= 1
                            return subprocess.CompletedProcess(
                                cmd, 0,
                                _aatv_reply('configuration', {'record': _record_payload(), 'inFlight': True, 'pending': []}),
                                '',
                            )
                        if state['phase'] == 'inspecting':
                            state['phase'] = 'prepared'
                        elif state['phase'] == 'applying':
                            state['phase'] = 'active'
                            state['effective'] = 'high_contrast'
                        elif state['phase'] == 'restoring':
                            state['phase'] = 'restored'
                            state['effective'] = 'standard'
                        pending = [state['op_id']] if state['phase'] == 'active' else []
                        return subprocess.CompletedProcess(
                            cmd, 0,
                            _aatv_reply('configuration', {'record': _record_payload(), 'inFlight': False, 'pending': pending}),
                            '',
                        )
                raise AssertionError(f'unexpected aatv command: {cmd_str}')
            if cmd_str[0] == 'xcrun':
                events.append(('simctl', cmd_str[2:]))
                return subprocess.CompletedProcess(cmd, 0, '', '')
            if cmd_str[0] == 'xcodebuild':
                self.assertFalse(state['remote_open'], 'Remote session must be closed before xcodebuild runs')
                sid = kwargs['env']['TEST_RUNNER_AX_SCREEN']
                events.append(('xcodebuild', sid))
                if fail_on_screen == sid:
                    raise RuntimeError('simulated_xcodebuild_crash')
                xcr = Path(cmd_str[cmd_str.index('-resultBundlePath') + 1])
                xcr.mkdir(parents=True, exist_ok=True)
                return subprocess.CompletedProcess(cmd, 0, 'TEST EXECUTE SUCCEEDED\n', '')
            raise AssertionError(f'unexpected command: {cmd_str}')

        return run_fn

    def test_happy_path_capture_restore_and_blind_review_pack(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            ttr_root = tmp_path / 'ttr'
            empty_map = ttr_root / '.local-work/phase2-tranche3/live-results/empty-map/navigation-knowledge.json'
            empty_map.parent.mkdir(parents=True)
            empty_map.write_text('{"version": 1, "entries": []}\n')
            aatv_cli = ttr_root / 'bin/aatv'
            aatv_cli.parent.mkdir(parents=True)
            aatv_cli.write_text('#!/bin/sh\n')

            out_root = tmp_path / 'capture-v1'
            review_dir = tmp_path / 'review-pack-v1'
            events = []
            run_fn = self._mock_harness(events)

            def fake_export(xcresult, out):
                sid = xcresult.stem
                bundle = f'com.example.{sid}'
                app_tail = bundle.split('.')[-1]
                digest = hashlib.sha256(sid.encode()).digest()
                _make_fake_draft(out, f'{app_tail}-{sid}-00', f'{sid}-00', bundle,
                                 focus_state='unknown' if 'nf' in sid else 'focused',
                                 inputs_sent=1, started=100.0, ended=100.5,
                                 color=(digest[0], digest[1], digest[2]))
                _make_fake_draft(out, f'{app_tail}-{sid}-01-down', f'{sid}-01-down', bundle,
                                 focus_state='focused', inputs_sent=2, started=101.0, ended=101.5,
                                 color=((digest[0] + 10) % 255, digest[1], digest[2]))
                return [{'screen': f'{app_tail}-{sid}-00'}]

            routes = [
                {'screen_id': 's1', 'bundle': 'com.apple.TVSettings', 'app_slug': 'TVSettings', 'layout_family': 'settings-root', 'route': '', 'sweep': 'down:1', 'candidate_no_focus': False},
                {'screen_id': 'nf1', 'bundle': 'org.jellyfin.swiftfin', 'app_slug': 'Swiftfin', 'layout_family': 'sf-playback', 'route': 'Play', 'sweep': '', 'candidate_no_focus': True},
                {'screen_id': 'nf2', 'bundle': 'com.thatcube.Plozz', 'app_slug': 'Plozz', 'layout_family': 'pz-playback', 'route': 'Play', 'sweep': '', 'candidate_no_focus': True},
                {'screen_id': 'nf3', 'bundle': 'org.nuiak.rc561.strimr', 'app_slug': 'Strimr', 'layout_family': 'st-playback', 'route': 'Play', 'sweep': '', 'candidate_no_focus': True},
            ]

            res = cap.capture_hcf_benchmark(
                out_root=out_root,
                review_dir=review_dir,
                ttr_root=ttr_root,
                aatv_cli=aatv_cli,
                routes=routes,
                min_layouts=4,
                min_nofocus_candidates=3,
                run_fn=run_fn,
                sleep_fn=lambda _: None,
                export_fn=fake_export,
            )

            self.assertTrue(res['restoration']['restoredVerified'])
            self.assertEqual(res['restoration']['restoredObserved'], 'standard')
            self.assertEqual(res['restoration']['originalFocusStyle'], 'standard')

            restoration_disk = json.loads((out_root / 'profile-restoration.json').read_text())
            self.assertTrue(restoration_disk['restoredVerified'])
            self.assertEqual(restoration_disk['restoredPhase'], 'restored')
            self.assertEqual(restoration_disk['pending'], [])
            self.assertRegex(restoration_disk['profileEvidenceSHA256'], r'^[0-9a-f]{64}$')

            # Verify disconnect happened before any xcodebuild invocation
            first_xb = next(i for i, e in enumerate(events) if e[0] == 'xcodebuild')
            disconnects_before = [e for e in events[:first_xb] if e[0] == 'aatv' and e[1][:3] == ['simulator', 'remote', 'disconnect']]
            self.assertEqual(len(disconnects_before), 1)
            # Verify com.apple.TVSettings was terminated (and never launched) before enable connect
            enable_connect_idx = next(i for i, e in enumerate(events) if e[0] == 'aatv' and e[1][:3] == ['simulator', 'remote', 'connect'])
            self.assertTrue(any(e[0] == 'simctl' and e[1][0] == 'terminate' and e[1][2] == 'com.apple.TVSettings' for e in events[:enable_connect_idx]))
            self.assertFalse(any(e[0] == 'simctl' and e[1][0] == 'launch' and e[1][2] == 'com.apple.TVSettings' for e in events[:enable_connect_idx]))
            # Verify TVSettings terminate + configuration restore happened after last xcodebuild
            last_xb = max(i for i, e in enumerate(events) if e[0] == 'xcodebuild')
            restore_connect_idx = max(i for i, e in enumerate(events) if e[0] == 'aatv' and e[1][:3] == ['simulator', 'remote', 'connect'])
            self.assertTrue(any(e[0] == 'simctl' and e[1][0] == 'terminate' and e[1][2] == 'com.apple.TVSettings' for e in events[last_xb:restore_connect_idx]))
            restores_after = [e for e in events[last_xb:] if e[0] == 'aatv' and e[1][:2] == ['configuration', 'restore']]
            self.assertEqual(len(restores_after), 1)

            cases_doc = json.loads((review_dir / 'cases.json').read_text())
            self.assertEqual(cases_doc['focusStyle'], 'high_contrast')
            self.assertGreaterEqual(len(cases_doc['cases']), 4)
            self.assertTrue(cap.verify_blind_review_pack(review_dir))
            meta0 = json.loads((review_dir / 'metadata' / f"{cases_doc['cases'][0]['id']}.json").read_text())
            self.assertEqual(meta0['focusStyle'], 'high_contrast')
            self.assertEqual(len(meta0['beforeAfterPairIDs']), 2)
            self.assertIn('captureStartedAt', meta0['sequenceFrames'][0])

    def test_failure_during_capture_still_restores_focus_style(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            ttr_root = tmp_path / 'ttr'
            aatv_cli = ttr_root / 'bin/aatv'
            aatv_cli.parent.mkdir(parents=True)
            aatv_cli.write_text('#!/bin/sh\n')
            out_root = tmp_path / 'capture-v1'
            review_dir = tmp_path / 'review-pack-v1'
            events = []
            run_fn = self._mock_harness(events, fail_on_screen='crash-here')

            routes = [
                {'screen_id': 'ok1', 'bundle': 'com.apple.TVSettings', 'app_slug': 'TVSettings', 'layout_family': 'settings-root'},
                {'screen_id': 'crash-here', 'bundle': 'com.apple.TVSettings', 'app_slug': 'TVSettings', 'layout_family': 'settings-general'},
            ]
            with self.assertRaisesRegex(RuntimeError, 'simulated_xcodebuild_crash'):
                cap.capture_hcf_benchmark(
                    out_root=out_root,
                    review_dir=review_dir,
                    ttr_root=ttr_root,
                    aatv_cli=aatv_cli,
                    routes=routes,
                    min_layouts=1,
                    min_nofocus_candidates=0,
                    run_fn=run_fn,
                    sleep_fn=lambda _: None,
                    export_fn=lambda x, o: [],
                )
            restoration = json.loads((out_root / 'profile-restoration.json').read_text())
            self.assertTrue(restoration['restoredVerified'])
            self.assertEqual(restoration['restoredObserved'], 'standard')
            self.assertIn('simulated_xcodebuild_crash', restoration['captureError'])

    def test_blind_pack_deduplicates_and_rejects_model_keys(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            drafts_root = tmp_path / 'drafts'
            _make_fake_draft(drafts_root / 'r1', 'app-r1-00', 'r1-00', 'com.apple.TVSettings', color=(11, 22, 33))
            # Exact duplicate pixel PNG for r2 should deduplicate away
            _make_fake_draft(drafts_root / 'r2', 'app-r2-00', 'r2-00', 'com.apple.TVSettings', color=(11, 22, 33))
            _make_fake_draft(drafts_root / 'r3', 'app-r3-00', 'r3-00', 'org.jellyfin.swiftfin', color=(44, 55, 66))

            review_dir = tmp_path / 'review'
            cases = cap.build_review_pack(
                [
                    {'screen_id': 'r1', 'app_slug': 'TVSettings', 'layout_family': 'a', 'passed': True},
                    {'screen_id': 'r2', 'app_slug': 'TVSettings', 'layout_family': 'b', 'passed': True},
                    {'screen_id': 'r3', 'app_slug': 'Swiftfin', 'layout_family': 'c', 'passed': True},
                ],
                drafts_root,
                review_dir,
                profile_evidence_sha256='a' * 64,
            )
            self.assertEqual([c['id'] for c in cases], ['app-r1-00', 'app-r3-00'])

            # Injecting a forbidden model key fails verify_blind_review_pack
            (review_dir / 'drafts' / 'app-r1-00.json').write_text(json.dumps({'predictions': [{'confidence': 0.99}]}))
            with self.assertRaisesRegex(ValueError, 'blindness_violation'):
                cap.verify_blind_review_pack(review_dir)

            # Exclusion removes matching screen_id cleanly
            review_excl = tmp_path / 'review-excl'
            cases_excl = cap.build_review_pack(
                [
                    {'screen_id': 'r1', 'app_slug': 'TVSettings', 'layout_family': 'a', 'passed': True},
                    {'screen_id': 'r3', 'app_slug': 'Swiftfin', 'layout_family': 'c', 'passed': True},
                ],
                drafts_root,
                review_excl,
                profile_evidence_sha256='a' * 64,
                exclude_screen_ids=('r1',),
            )
            self.assertEqual([c['id'] for c in cases_excl], ['app-r3-00'])


if __name__ == '__main__':
    unittest.main()
