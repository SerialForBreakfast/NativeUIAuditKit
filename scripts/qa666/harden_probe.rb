#!/usr/bin/env ruby
# QA666 hardening probes (Joe, 2026-11-26: "try to break it").
# The probes send bad input, stale identities, races and lifecycle edge cases to TTR's aatv CLI.
# Each probe records the exit code, the error and the elapsed time. After each probe a health check reads:
# - app status (no active command, no queued command);
# - Simulator readiness and ownership;
# - the TTR app process ID (a crash changes it).
# Safety limits: no Home press, no Simulator restart or erase, no settings change. Writes stay in the TTR worktree.
#
# Usage: QA666_TTR_ROOT=TTR_WORKTREE ruby harden_probe.rb SIGNED_AATV SIMULATOR_ID NEW_RUN_DIRECTORY [GROUP...]
# Groups: input, sdk, session, race, fixture (default: all).
ttr = ENV.fetch('QA666_TTR_ROOT')
require File.join(ttr, 'Scripts/run-haiku-watchlist')
require 'open3'
require 'json'
require 'securerandom'
require 'timeout'
require 'digest'
require 'base64'
require_relative 'mcp_client'
require File.join(ttr, 'Scripts/lib/watchlist-recipe')

AccessibilityProfileHCF = { 'id' => 'hcf-v1', 'settings' => [{ 'setting' => 'focus_style', 'value' => 'high_contrast' }] }.freeze
AccessibilityProfileBold = { 'id' => 'qa666-bold', 'settings' => [{ 'setting' => 'bold_text', 'value' => 'on' }] }.freeze

class HardenProbe < NorthstarTrial
  GROUPS = %w[input sdk sdkpar session race fixture gaps perturb mcp config config2 config3 reset diag diag3 rate limits explore explore2 estop hold
              route intent sdiag smap reviewed fuzz scenes workspace profile2 smap2 chaos intent2].freeze
  FIXTURE_ARGS = ['--fixture-northstar', '--fixture-sdk-layout'].freeze

  def initialize(cli, sim, out)
    super(cli, sim, out)
    @rows = []
    @app_pid = app_pid
  end

  def app_pid
    `pgrep -f #{File.dirname(File.dirname(File.realpath(@cli)))}/MacOS/TVTestRig`.split.map(&:to_i).min
  end

  # 1 aatv call that never raises. The result keeps exit status, success, error text, data and elapsed time.
  def raw(*args, timeout_ms: '30000', project: @root, limit: 45)
    pre = project ? ['--project', project] : []
    pre += ['--json']
    pre += ['--timeout-ms', timeout_ms] if timeout_ms
    t0 = Process.clock_gettime(Process::CLOCK_MONOTONIC)
    out = err = ''; status = nil
    Timeout.timeout(limit) { out, err, status = Open3.capture3([@cli, @cli], *pre, *args) }
    ms = ((Process.clock_gettime(Process::CLOCK_MONOTONIC) - t0) * 1000).round
    value = JSON.parse(out) rescue nil
    data = value.is_a?(Hash) && value['data'].is_a?(Hash) ? (value['data'].values.first || {})['_0'] : nil
    { 'exit' => status&.exitstatus, 'success' => value.is_a?(Hash) ? value['success'] : nil, 'json' => !value.nil?,
      'error' => value.is_a?(Hash) ? value['error'] : nil, 'data' => data, 'ms' => ms,
      'stdoutBytes' => out.bytesize, 'stderrTail' => (value ? nil : err.lines.reject { |l| l.start_with?('[TVTR-') }.last(3).join) }
  rescue Timeout::Error
    { 'exit' => nil, 'success' => nil, 'error' => "client timeout #{limit} s", 'ms' => limit * 1000 }
  end

  def health(expect_session: false)
    s = raw('status')['data'] || {}
    r = raw('simulator', 'readiness', '--simulator-udid', @sim)['data'] || {}
    pid = app_pid
    idle = s['commandActive'] == false && s['observationActive'] == false && s['queuedCommandCount'] == 0
    clear = r['can_run'] == true && (r['ownership'] || []).all? { |o| o['state'] == 'clear' }
    { 'idle' => idle, 'clear' => clear, 'pidSame' => pid == @app_pid, 'pid' => pid,
      'ownership' => (r['ownership'] || []).map { |o| o.slice('owner', 'state', 'kind', 'resource').compact }.reject(&:empty?),
      'ok' => idle && pid == @app_pid && (expect_session || clear) }
  end

  # expect: :refuse (must fail with a JSON error), :accept (must succeed), or :observe (record only).
  def probe(group, name, expect, expect_session: false)
    result = begin
      yield
    rescue => e
      { 'exception' => "#{e.class}: #{e.message}"[0, 400] }
    end
    result = result.is_a?(Hash) && result.key?('exit') ? result : { 'detail' => result }
    verdict = case expect
              when :refuse then result['success'] == false && result['json'] && result['exit'] != 0 ? 'pass' : 'FAIL'
              when :accept then result['success'] == true && [0, nil].include?(result['exit']) ? 'pass' : 'FAIL'
              else 'observed'
              end
    verdict = 'FAIL' if result['exception'] && expect != :observe
    h = health(expect_session: expect_session)
    verdict = 'FAIL-health' unless h['ok']
    row = { 'group' => group, 'probe' => name, 'expect' => expect.to_s, 'verdict' => verdict, 'result' => trim(result), 'health' => h,
            'at' => Time.now.utc.iso8601(3) }
    @rows << row
    File.open(@out + '/probes.jsonl', 'a') { |f| f.puts(JSON.generate(row)) }
    puts format('%-8s %-55s %-7s %-11s %s', group, name, expect, verdict, (result['error'] || result['exception'] || '').to_s[0, 90])
    STDOUT.flush
    @app_pid = h['pid'] if h['pid'] # Keep probing after a crash; the crash stays in the record.
    row
  end

  def trim(v)
    case v
    when Hash then v.transform_values { |x| trim(x) }
    when Array then v.first(20).map { |x| trim(x) }
    when String then v.size > 600 ? v[0, 600] + "…(#{v.size})" : v
    else v
    end
  end

  def fake
    SecureRandom.uuid.upcase
  end

  def connect_session
    r = raw('simulator', 'remote', 'connect', '--simulator-udid', @sim)
    @session = r.dig('data', 'operationID')
    r
  end

  def state_of(session)
    raw('simulator', 'remote', 'status', '--simulator-udid', @sim, '--session', session).dig('data', 'state')
  end

  def wait_state(session, seconds)
    deadline = Process.clock_gettime(Process::CLOCK_MONOTONIC) + seconds
    seen = []
    loop do
      s = state_of(session)
      seen << s unless seen.last == s
      return [s, seen] if yield(s)
      return [s, seen] if Process.clock_gettime(Process::CLOCK_MONOTONIC) >= deadline
      sleep 0.5
    end
  end

  # Close a session; send 1 more disconnect only when the first is lost (seen on a356aace). Returns the states seen.
  def close(session)
    return nil unless session
    wait_state(session, 120) { |s| s && s != 'starting' }
    raw('simulator', 'remote', 'disconnect', '--simulator-udid', @sim, '--session', session)
    s, seen = wait_state(session, 60) { |x| x == 'closed' }
    if s != 'closed'
      raw('simulator', 'remote', 'disconnect', '--simulator-udid', @sim, '--session', session)
      s, more = wait_state(session, 60) { |x| x == 'closed' }
      seen += ['(2nd disconnect)'] + more
    end
    @session = nil if @session == session
    { 'final' => s, 'seen' => seen }
  end

  def press_raw(session, button)
    raw('simulator', 'remote', 'press', '--simulator-udid', @sim, '--session', session, '--button', button)
  end

  def snapshot_raw(enroll = @enroll, endpoint = @endpoint)
    raw('sdk', 'snapshot', '--endpoint', endpoint, '--enrollment', enroll)
  end

  # ---------------------------------------------------------------- input validation (no live session)
  def group_input
    u = @sim
    probe('input', 'unknown top-level command', :refuse) { raw('frobnicate') }
    probe('input', 'no command', :refuse) { raw }
    probe('input', 'timeout-ms 0', :refuse) { raw('status', timeout_ms: '0') }
    probe('input', 'timeout-ms 30001', :refuse) { raw('status', timeout_ms: '30001') }
    probe('input', 'timeout-ms -5', :refuse) { raw('status', timeout_ms: '-5') }
    probe('input', 'timeout-ms abc', :refuse) { raw('status', timeout_ms: 'abc') }
    probe('input', 'timeout-ms 1 on readiness', :observe) { raw('simulator', 'readiness', '--simulator-udid', u, timeout_ms: '1') }
    probe('input', '--project nonexistent path', :refuse) { raw('status', project: @root + '/no-such-dir') }
    probe('input', '--project other existing dir', :refuse) { raw('status', project: File.dirname(@root)) }
    probe('input', 'readiness: udid not a UUID', :refuse) { raw('simulator', 'readiness', '--simulator-udid', 'not-a-uuid') }
    probe('input', 'readiness: unknown UUID', :refuse) { raw('simulator', 'readiness', '--simulator-udid', fake) }
    probe('input', 'readiness: lowercase UDID', :accept) { raw('simulator', 'readiness', '--simulator-udid', u.downcase) }
    probe('input', 'remote status: random session', :refuse) { raw('simulator', 'remote', 'status', '--simulator-udid', u, '--session', fake) }
    probe('input', 'remote status: session not a UUID', :refuse) { raw('simulator', 'remote', 'status', '--simulator-udid', u, '--session', '../../etc') }
    probe('input', 'remote press: random session', :refuse) { press_raw(fake, 'up') }
    probe('input', 'remote press: invalid button', :refuse) { press_raw(fake, 'sideways') }
    probe('input', 'remote press: button "Up" (case)', :refuse) { press_raw(fake, 'Up') }
    probe('input', 'remote press: empty button', :refuse) { press_raw(fake, '') }
    probe('input', 'remote press: no --session', :refuse) { raw('simulator', 'remote', 'press', '--simulator-udid', u, '--button', 'up') }
    probe('input', 'remote press: duplicated --button', :refuse) { raw('simulator', 'remote', 'press', '--simulator-udid', u, '--session', fake, '--button', 'up', '--button', 'down') }
    probe('input', 'remote hold: 99 ms', :refuse) { raw('simulator', 'remote', 'hold', '--simulator-udid', u, '--session', fake, '--button', 'up', '--duration-ms', '99') }
    probe('input', 'remote hold: 2001 ms', :refuse) { raw('simulator', 'remote', 'hold', '--simulator-udid', u, '--session', fake, '--button', 'up', '--duration-ms', '2001') }
    probe('input', 'remote hold: back (not allowed)', :refuse) { raw('simulator', 'remote', 'hold', '--simulator-udid', u, '--session', fake, '--button', 'back', '--duration-ms', '500') }
    probe('input', 'text-insert 20,000 chars, random session', :refuse) { raw('simulator', 'remote', 'text-insert', '--simulator-udid', u, '--session', fake, '--bundle-id', @bundle, '--field-id', 'x', '--text', 'a' * 20_000) }
    probe('input', 'text-insert NUL and RTL text', :refuse) { raw('simulator', 'remote', 'text-insert', '--simulator-udid', u, '--session', fake, '--bundle-id', @bundle, '--field-id', 'x', '--text', "a‮b\u0001c") }
    probe('input', 'intent resolve: malformed JSON', :refuse) { raw('intent', 'resolve', '--request-json', '{') }
    probe('input', 'intent resolve: empty object', :refuse) { raw('intent', 'resolve', '--request-json', '{}') }
    probe('input', 'intent resolve: 1 MB JSON', :refuse) { raw('intent', 'resolve', '--request-json', JSON.generate('pad' => 'x' * 1_000_000)) }
    probe('input', 'intent resolve: deep nesting 5,000', :refuse) { raw('intent', 'resolve', '--request-json', '[' * 5000 + ']' * 5000) }
    probe('input', 'intent run: schema version 999', :refuse) { raw('intent', 'run', '--request-json', JSON.generate('schemaVersion' => 999, 'simulatorUDID' => u, 'kind' => 'focus', 'target' => 'northstar.watch')) }
    probe('input', 'intent inspect: missing dir', :refuse) { raw('intent', 'inspect', '--evidence-dir', @root + '/no-such-evidence') }
    probe('input', 'intent inspect: dir is /', :refuse) { raw('intent', 'inspect', '--evidence-dir', '/') }
    probe('input', 'fixture launch: unknown scenario', :refuse) { raw('fixture', 'launch', '--simulator-udid', u, '--scenario', 'no-such-scenario') }
    probe('input', 'fixture readiness: non-loopback URL', :refuse) { raw('fixture', 'readiness', '--fixture-url', 'http://192.0.2.1:8080', '--wait-ms', '0') }
    probe('input', 'fixture readiness: wait-ms 15001', :refuse) { raw('fixture', 'readiness', '--fixture-url', 'http://127.0.0.1:8080', '--wait-ms', '15001') }
    probe('input', 'session export: output is existing /', :refuse) { raw('session', 'export', fake, '--output', '/') }
    probe('input', 'exploration start: max-inputs 0', :refuse) { raw('exploration', 'start', '--simulator-udid', u, '--session', fake, '--max-inputs', '0') }
    probe('input', 'exploration start: max-inputs 2001', :refuse) { raw('exploration', 'start', '--simulator-udid', u, '--session', fake, '--max-inputs', '2001') }
    probe('input', 'simulator restart without --confirm-exclusive', :refuse) { raw('simulator', 'restart', '--simulator-udid', fake) }
    probe('input', '20 parallel status reads', :observe) do
      rs = Array.new(20) { Thread.new { raw('status') } }.map(&:value)
      { 'ok' => rs.count { |r| r['success'] }, 'errors' => rs.map { |r| r['error'] }.compact.uniq, 'maxMs' => rs.map { |r| r['ms'] }.max }
    end
  end

  # ---------------------------------------------------------------- SDK identity (Fixture running, no session)
  def group_sdk
    restart(FIXTURE_ARGS, WATCH)
    good = @enroll
    probe('sdk', 'snapshot: valid enrollment', :accept) { snapshot_raw }
    probe('sdk', 'snapshot: missing enrollment file', :refuse) { snapshot_raw(@out + '/none.json') }
    bad = @out + '/enroll-corrupt.json'; File.write(bad, '{"runID":')
    probe('sdk', 'snapshot: corrupt enrollment JSON', :refuse) { snapshot_raw(bad) }
    e = JSON.parse(File.read(good))
    wrong = @out + '/enroll-wrong-secret.json'
    save(wrong, e.merge('secretBase64' => Base64.strict_encode64(SecureRandom.random_bytes(32))))
    probe('sdk', 'snapshot: wrong secret', :refuse) { snapshot_raw(wrong) }
    short = @out + '/enroll-short-secret.json'
    save(short, e.merge('secretBase64' => Base64.strict_encode64('x')))
    probe('sdk', 'snapshot: 1-byte secret', :refuse) { snapshot_raw(short) }
    other = @out + '/enroll-other-run.json'
    save(other, e.merge('runID' => fake))
    probe('sdk', 'snapshot: other runID', :refuse) { snapshot_raw(other) }
    pidx = @out + '/enroll-other-pid.json'
    save(pidx, e.merge('processID' => 1))
    probe('sdk', 'snapshot: processID 1', :refuse) { snapshot_raw(pidx) }
    app = @out + '/enroll-other-app.json'
    save(app, e.merge('appID' => 'com.apple.TVSettings'))
    probe('sdk', 'snapshot: other appID', :refuse) { snapshot_raw(app) }
    probe('sdk', 'snapshot: non-loopback endpoint', :refuse) { snapshot_raw(good, 'http://192.0.2.1:8080/diagnostics/sdk/probe') }
    probe('sdk', 'snapshot: closed loopback port', :refuse) { snapshot_raw(good, 'http://127.0.0.1:1/diagnostics/sdk/probe') }
    probe('sdk', 'snapshot: https loopback', :refuse) { snapshot_raw(good, 'https://127.0.0.1:8080/diagnostics/sdk/probe') }
    probe('sdk', 'snapshot: userinfo in URL', :refuse) { snapshot_raw(good, 'http://evil@127.0.0.1:8080/diagnostics/sdk/probe') }
    probe('sdk', '8 parallel snapshots', :observe) do
      rs = Array.new(8) { Thread.new { snapshot_raw(good) } }.map(&:value)
      { 'ok' => rs.count { |r| r['success'] && r.dig('data', 'fresh') }, 'runIDs' => rs.map { |r| r.dig('data', 'runID') }.uniq,
        'errors' => rs.map { |r| r['error'] }.compact.uniq, 'maxMs' => rs.map { |r| r['ms'] }.max }
    end
    # Stale identity: relaunch the Fixture, then use the old enrollment.
    old = @out + '/enroll-previous-run.json'; FileUtils.cp(good, old)
    t0 = Process.clock_gettime(Process::CLOCK_MONOTONIC)
    restart(FIXTURE_ARGS, WATCH)
    relaunch_ms = ((Process.clock_gettime(Process::CLOCK_MONOTONIC) - t0) * 1000).round
    probe('sdk', 'snapshot: enrollment of previous Fixture run', :refuse) { snapshot_raw(old) }
    probe('sdk', 'snapshot: new enrollment after relaunch', :accept) { snapshot_raw.merge('relaunchToFocusMs' => relaunch_ms) }
  end

  # ---------------------------------------------------------------- parallel SDK reads (2 to 8 at once)
  def group_sdkpar
    restart(FIXTURE_ARGS, WATCH)
    probe('sdkpar', '8 sequential snapshots', :observe) do
      rs = Array.new(8) { snapshot_raw }
      { 'fresh' => rs.count { |r| r.dig('data', 'fresh') }, 'issues' => rs.flat_map { |r| (r.dig('data', 'issues') || []).map { |i| i['code'] } }.tally }
    end
    [2, 4, 8].each do |n|
      probe('sdkpar', "#{n} parallel snapshots x 3", :observe) do
        rs = Array.new(3) { Array.new(n) { Thread.new { snapshot_raw } }.map(&:value) }.flatten
        { 'fresh' => rs.count { |r| r.dig('data', 'fresh') }, 'of' => rs.size, 'maxMs' => rs.map { |r| r['ms'] }.max,
          'issues' => rs.flat_map { |r| (r.dig('data', 'issues') || []).map { |i| i['code'] } }.tally,
          'actions' => rs.flat_map { |r| (r.dig('data', 'issues') || []).map { |i| i['action'] } }.uniq.first(3) }
      end
    end
    probe('sdkpar', 'snapshot + fixture GET /diagnostics/sdk at once', :observe) do
      t = [Thread.new { snapshot_raw }, Thread.new { get('/diagnostics/sdk') rescue { 'error' => $!.message } }].map(&:value)
      { 'snapshotFresh' => t[0].dig('data', 'fresh'), 'issues' => t[0].dig('data', 'issues'), 'archiveRun' => t[1]['runID'] }
    end
  end

  # ---------------------------------------------------------------- idle event gaps (0 inputs)
  def gap_row(r, t0)
    d = r['data'] || {}
    ev = d['events'] || []
    { 't' => (Process.clock_gettime(Process::CLOCK_MONOTONIC) - t0).round(1), 'fresh' => d['fresh'], 'offset' => d['offset'],
      'events' => ev.size, 'firstSeq' => ev.first && (ev.first['sequence'] || ev.first['seq']), 'lastSeq' => ev.last && (ev.last['sequence'] || ev.last['seq']),
      'kinds' => ev.map { |e| e['kind'] || e['type'] || e['name'] }.tally, 'coverage' => d['coverage'],
      'issues' => (d['issues'] || []).map { |i| i['code'] } }
  end

  def group_gaps
    restart(FIXTURE_ARGS, WATCH)
    t0 = Process.clock_gettime(Process::CLOCK_MONOTONIC)
    probe('gaps', 'first snapshot after launch (full)', :observe) { r = snapshot_raw; save(@out + '/first-snapshot.json', r['data']); gap_row(r, t0) }
    probe('gaps', '10 idle snapshots, 1 s apart', :observe) { Array.new(10) { sleep 1; gap_row(snapshot_raw, t0) } }
    probe('gaps', '5 idle snapshots, 5 s apart', :observe) { Array.new(5) { sleep 5; gap_row(snapshot_raw, t0) } }
    probe('gaps', 'fixture /diagnostics/sdk archive', :observe) { a = get('/diagnostics/sdk'); save(@out + '/archive.json', a); a.keys }
  end

  # ---------------------------------------------------------------- does a read change the Fixture? (event cost of 1 read)
  def seq
    get('/diagnostics/sdk')['latestSequence']
  end

  def cost(label)
    a = seq; yield; sleep 1.5; b = seq
    { 'read' => label, 'events' => b - a }
  end

  def group_perturb
    restart(FIXTURE_ARGS, WATCH)
    sleep 2
    probe('perturb', 'event cost of each read type', :observe) do
      rows = []
      rows << cost('idle 1.5 s (2 archive GETs only)') {}
      rows << cost('idle 1.5 s again') {}
      rows << cost('sdk snapshot') { snapshot_raw }
      rows << cost('sdk focus') { raw('sdk', 'focus', '--endpoint', @endpoint, '--enrollment', @enroll) }
      rows << cost('sdk elements') { raw('sdk', 'elements', '--endpoint', @endpoint, '--enrollment', @enroll) }
      rows << cost('sdk layout') { raw('sdk', 'layout', '--endpoint', @endpoint, '--enrollment', @enroll) }
      rows << cost('fixture GET /device') { get('/device') }
      rows << cost('fixture GET /diagnostics/benchmark-evidence') { get('/diagnostics/benchmark-evidence') }
      rows << cost('sdk snapshot again') { snapshot_raw }
      rows
    end
    probe('perturb', 'quiet test: 1 GET, then 10 s with no request', :observe) do
      out = []
      sleep 10
      3.times { a = seq; sleep 10; b = seq; out << { 'quiet10sEvents' => b - a } }
      out
    end
    probe('perturb', 'burst after 1 GET: sequence at 0.1 s steps', :observe) do
      sleep 10
      t0 = Process.clock_gettime(Process::CLOCK_MONOTONIC)
      base = seq
      Array.new(15) { sleep 0.1; s1 = seq; { 't' => (Process.clock_gettime(Process::CLOCK_MONOTONIC) - t0).round(2), 'delta' => s1 - base } }
    end
  end

  # ---------------------------------------------------------------- interaction cost: CLI process per call vs 1 MCP connection
  def mcp
    @mcp ||= TTRMCPClient.new(File.join(File.dirname(@cli), 'tvtestrig-mcp'), project: @root).tap(&:start)
  end

  # 1 MCP tool call that never raises. Same keys as #raw where they apply.
  def mcall(name, args = {}, timeout: 45)
    t0 = Process.clock_gettime(Process::CLOCK_MONOTONIC)
    r = mcp.call(name, args, timeout: timeout)
    ms = ((Process.clock_gettime(Process::CLOCK_MONOTONIC) - t0) * 1000).round
    res = r['result'] || {}
    sc = res['structuredContent']
    text = (res['content'] || []).map { |c| c['text'] }.compact.join
    { 'success' => r['error'].nil? && res['isError'] != true, 'ms' => ms, 'data' => sc, 'error' => r['error'] || (res['isError'] ? text[0, 400] : nil),
      'bytes' => JSON.generate(r).bytesize }
  rescue => e
    { 'success' => false, 'error' => "#{e.class}: #{e.message}"[0, 300], 'ms' => nil }
  end

  def stats(rows)
    ms = rows.map { |r| r['ms'] }.compact.sort
    { 'n' => rows.size, 'ok' => rows.count { |r| r['success'] }, 'medianMs' => ms[ms.size / 2], 'maxMs' => ms.last,
      'errors' => rows.map { |r| r['error'] }.compact.map { |e| e.to_s[0, 160] }.uniq.first(3) }
  end

  def group_mcp
    probe('mcp', 'readiness x10: CLI', :observe) { stats(Array.new(10) { raw('simulator', 'readiness', '--simulator-udid', @sim) }) }
    probe('mcp', 'readiness x10: MCP', :observe) { stats(Array.new(10) { mcall('simulator.readiness', 'simulator_udid' => @sim) }) }
    probe('mcp', 'efficiency report (before)', :observe) { mcall('edge.efficiency_report') }
    restart(FIXTURE_ARGS, WATCH)
    probe('mcp', 'sdk snapshot x10: CLI', :observe) do
      rs = Array.new(10) { snapshot_raw }
      stats(rs).merge('fresh' => rs.count { |r| r.dig('data', 'fresh') }, 'bytes' => rs.map { |r| r['stdoutBytes'] }.max)
    end
    probe('mcp', 'sdk snapshot x10: MCP sdk.inspect', :observe) do
      rs = Array.new(10) { mcall('sdk.inspect', 'operation' => 'snapshot', 'endpoint' => @endpoint, 'enrollment' => @enroll) }
      stats(rs).merge('fresh' => rs.count { |r| r.dig('data', 'fresh') }, 'bytes' => rs.map { |r| r['bytes'] }.max,
                      'keys' => (rs.first['data'] || {}).keys.first(20))
    end
    probe('mcp', 'sdk focus x10: CLI (smaller read)', :observe) do
      rs = Array.new(10) { raw('sdk', 'focus', '--endpoint', @endpoint, '--enrollment', @enroll) }
      stats(rs).merge('bytes' => rs.map { |r| r['stdoutBytes'] }.max, 'focus' => rs.last.dig('data', 'currentFocusID') || (rs.last['data'] || {}).keys.first(12))
    end
    connect_session; s = @session
    wait_state(s, 120) { |x| x == 'ready' }
    probe('mcp', 'press x10 (right/left): CLI', :observe, expect_session: true) do
      stats(%w[right left].cycle.first(10).map { |b| r = press_raw(s, b); r['success'] &&= r.dig('data', 'state') == 'delivered'; r })
    end
    probe('mcp', 'press x10 (right/left): MCP simulator.remote', :observe, expect_session: true) do
      rs = %w[right left].cycle.first(10).map do |b|
        r = mcall('simulator.remote', 'action' => 'press', 'simulator_udid' => @sim, 'session' => s, 'button' => b)
        r['state'] = (r['data'] || {})['state'] || ((r['data'] || {}).values.first || {})['state'] rescue nil
        r
      end
      stats(rs).merge('states' => rs.map { |r| r['state'] }.tally, 'sample' => JSON.generate(rs.first['data'])[0, 300])
    end
    probe('mcp', 'press + snapshot loop x5: MCP (planner step cost)', :observe, expect_session: true) do
      t0 = Process.clock_gettime(Process::CLOCK_MONOTONIC)
      rs = %w[right left right left right].map do |b|
        mcall('simulator.remote', 'action' => 'press', 'simulator_udid' => @sim, 'session' => s, 'button' => b)
        mcall('sdk.inspect', 'operation' => 'snapshot', 'endpoint' => @endpoint, 'enrollment' => @enroll)
      end
      { 'stepMs' => (((Process.clock_gettime(Process::CLOCK_MONOTONIC) - t0) * 1000) / 5).round, 'fresh' => rs.count { |r| r.dig('data', 'fresh') },
        'focus' => rs.map { |r| r.dig('data', 'currentFocusID') } }
    end
    probe('mcp', 'press + snapshot loop x5: CLI (current runner)', :observe, expect_session: true) do
      t0 = Process.clock_gettime(Process::CLOCK_MONOTONIC)
      rs = %w[right left right left right].map { |b| press_raw(s, b); sleep 0.28; snapshot_raw }
      { 'stepMs' => (((Process.clock_gettime(Process::CLOCK_MONOTONIC) - t0) * 1000) / 5).round, 'fresh' => rs.count { |r| r.dig('data', 'fresh') },
        'focus' => rs.map { |r| r.dig('data', 'currentFocusID') } }
    end
    probe('mcp', 'MCP helper killed mid-session: app and session survive', :observe, expect_session: true) do
      pid = mcp.instance_variable_get(:@wait).pid
      Process.kill('KILL', pid) rescue nil
      @mcp = nil
      sleep 1
      { 'killedHelper' => pid, 'sessionState' => state_of(s), 'cliPress' => press_raw(s, 'right').dig('data', 'state') }
    end
    probe('mcp', 'efficiency report (after)', :observe) { mcall('edge.efficiency_report') }
    close(s)
  ensure
    @mcp&.close; @mcp = nil
  end

  # ---------------------------------------------------------------- configuration: inspect, apply, restore and their edge cases
  def prof(action, session, extra = {})
    mcall('system_configuration.profile_start', { 'action' => action, 'simulator_udid' => @sim, 'session' => session }.merge(extra), timeout: 240)
  end

  def rec_view(r)
    d = r['data'] || {}
    rec = d['record'] || d
    { 'success' => r['success'], 'ms' => r['ms'], 'error' => r['error'], 'phase' => rec['phase'], 'id' => rec['id'], 'reason' => rec['reason'],
      'pending' => d['pending'], 'entries' => (rec['entries'] || []).map { |e| [e.dig('choice', 'setting'), e['original'], e['effective'], e['mutation']] } }
  end

  def cfg_cli(*a)
    raw('configuration', *a)
  end

  def group_config
    u = @sim; f = fake
    probe('config', 'profiles list (MCP)', :observe) { mcall('system_configuration.profiles') }
    probe('config', 'cli: inspect without --session', :refuse) { cfg_cli('inspect', '--simulator-udid', u, '--profile', 'hcf') }
    probe('config', 'cli: unknown profile name', :refuse) { cfg_cli('inspect', '--simulator-udid', u, '--session', f, '--profile', 'max') }
    probe('config', 'cli: --profile and --profile-json together', :refuse) { cfg_cli('inspect', '--simulator-udid', u, '--session', f, '--profile', 'hcf', '--profile-json', '{"id":"x","settings":[{"setting":"bold_text","value":"on"}]}') }
    bad = {
      'duplicate setting' => { 'id' => 'dup', 'settings' => [{ 'setting' => 'bold_text', 'value' => 'on' }, { 'setting' => 'bold_text', 'value' => 'off' }] },
      'value not allowed (focus_style on)' => { 'id' => 'v', 'settings' => [{ 'setting' => 'focus_style', 'value' => 'on' }] },
      'unknown setting' => { 'id' => 'u', 'settings' => [{ 'setting' => 'dark_mode', 'value' => 'on' }] },
      'empty settings' => { 'id' => 'e', 'settings' => [] },
      'id 65 bytes' => { 'id' => 'x' * 65, 'settings' => [{ 'setting' => 'bold_text', 'value' => 'on' }] },
      'extra key' => { 'id' => 'k', 'settings' => [{ 'setting' => 'bold_text', 'value' => 'on' }], 'force' => true },
      'extra key in row' => { 'id' => 'k', 'settings' => [{ 'setting' => 'bold_text', 'value' => 'on', 'restore' => false }] }
    }
    bad.each { |name, j| probe('config', "cli profile-json: #{name}", :refuse) { cfg_cli('inspect', '--simulator-udid', u, '--session', f, '--profile-json', JSON.generate(j)) } }
    probe('config', 'cli: apply without --operation', :refuse) { cfg_cli('apply', '--simulator-udid', u, '--session', f) }
    probe('config', 'cli: apply with --profile', :refuse) { cfg_cli('apply', '--simulator-udid', u, '--session', f, '--operation', fake, '--profile', 'hcf') }
    probe('config', 'cli: status with --session', :refuse) { cfg_cli('status', '--simulator-udid', u, '--session', f) }
    probe('config', 'cli: status of unknown operation', :observe) { cfg_cli('status', '--simulator-udid', u, '--operation', fake) }
    probe('config', 'cli: list with an option', :refuse) { cfg_cli('list', '--simulator-udid', u) }
    probe('config', 'status before (app-owned)', :observe) { mcall('system_configuration.profile_status', 'simulator_udid' => u) }

    connect_session; s = @session
    wait_state(s, 120) { |x| x == 'ready' }
    probe('config', 'MCP apply with random operation', :refuse, expect_session: true) { prof('apply', s, 'operation' => fake) }
    probe('config', 'MCP inspect with wrong session UUID', :refuse, expect_session: true) { prof('inspect', fake, 'profile_json' => JSON.generate(AccessibilityProfileHCF)) }
    op = nil
    probe('config', 'inspect hcf (navigates Settings)', :observe, expect_session: true) do
      r = prof('inspect', s, 'profile_json' => JSON.generate(AccessibilityProfileHCF)); v = rec_view(r); op = v['id']; v
    end
    probe('config', 'inspect hcf again (2nd operation)', :observe, expect_session: true) { v = rec_view(prof('inspect', s, 'profile_json' => JSON.generate(AccessibilityProfileHCF))); @op2 = v['id']; v }
    probe('config', 'restore before apply', :observe, expect_session: true) { rec_view(prof('restore', s, 'operation' => op)) }
    if op
      probe('config', 'apply hcf', :observe, expect_session: true) { rec_view(prof('apply', s, 'operation' => op)) }
      probe('config', 'apply hcf again (same operation)', :refuse, expect_session: true) { prof('apply', s, 'operation' => op) }
      probe('config', 'apply 2nd operation while 1st is active', :refuse, expect_session: true) { prof('apply', s, 'operation' => @op2) }
      probe('config', 'inspect new profile while active', :refuse, expect_session: true) { prof('inspect', s, 'profile_json' => JSON.generate(AccessibilityProfileBold)) }
      probe('config', 'readiness while restoration is owed', :observe, expect_session: true) { raw('simulator', 'readiness', '--simulator-udid', u) }
      probe('config', 'disconnect while restoration is owed', :observe, expect_session: true) do
        d = raw('simulator', 'remote', 'disconnect', '--simulator-udid', u, '--session', s)
        st, seen = wait_state(s, 60) { |x| %w[closed ready].include?(x) && seen_any?(x) }
        { 'disconnect' => d['success'], 'error' => d['error'], 'state' => st, 'seen' => seen }
      end
      s2 = nil
      probe('config', 'connect new session while restoration is owed', :observe, expect_session: true) do
        close(s) if state_of(s) != 'closed'
        r = connect_session; s2 = @session
        st, = wait_state(s2, 120) { |x| x == 'ready' } if s2
        { 'connect' => r['success'], 'error' => r['error'], 'session' => s2, 'state' => st }
      end
      s2 ||= s
      probe('config', 'restore with the new session', :observe, expect_session: true) { rec_view(prof('restore', s2, 'operation' => op)) }
      probe('config', 'restore again (idempotent)', :observe, expect_session: true) { rec_view(prof('restore', s2, 'operation' => op)) }
      probe('config', 'inspect hcf after restore: originals back', :observe, expect_session: true) { rec_view(prof('inspect', s2, 'profile_json' => JSON.generate(AccessibilityProfileHCF))) }
      probe('config', 'status after (operation)', :observe, expect_session: true) { mcall('system_configuration.profile_status', 'simulator_udid' => u, 'operation' => op) }
      close(s2)
    else
      close(s)
    end
    probe('config', 'cancel with nothing running', :observe) { cfg_cli('cancel') }
  end

  def op_record(op)
    r = raw('configuration', 'status', '--simulator-udid', @sim, '--operation', op)
    d = r['data'] || {}
    rec = d['record'] || {}
    { 'phase' => rec['phase'], 'reason' => rec['reason'], 'inFlight' => d['inFlight'], 'pending' => d['pending'],
      'entries' => (rec['entries'] || []).map { |e| [e.dig('choice', 'setting'), e['original'], e['effective'], e['mutation'], e.dig('reading', 'value')] } }
  end

  # Poll the saved record until the phase leaves the given phases. Returns the last record and the phases seen.
  def settle(op, from, seconds)
    seen = []; t0 = Process.clock_gettime(Process::CLOCK_MONOTONIC)
    loop do
      v = op_record(op)
      seen << v['phase'] unless seen.last == v['phase']
      el = (Process.clock_gettime(Process::CLOCK_MONOTONIC) - t0).round
      return v.merge('seen' => seen, 'seconds' => el) unless from.include?(v['phase']) || (v['inFlight'] && v['inFlight'] != [] && v['inFlight'] != {})
      return v.merge('seen' => seen, 'seconds' => el, 'timeout' => true) if el >= seconds
      sleep 2
    end
  end

  # 1 clean cycle: inspect, apply, restore, inspect again. Each step waits until its phase ends.
  def group_config2
    connect_session; s = @session
    wait_state(s, 120) { |x| x == 'ready' }
    op = nil
    probe('config2', 'inspect hcf, wait to end', :observe, expect_session: true) do
      v = rec_view(prof('inspect', s, 'profile_json' => JSON.generate(AccessibilityProfileHCF))); op = v['id']
      v.merge('settled' => op && settle(op, %w[inspecting], 200))
    end
    probe('config2', 'call during inspect (same session, status read)', :observe, expect_session: true) { raw('simulator', 'remote', 'status', '--simulator-udid', @sim, '--session', s) }
    phase = op && op_record(op)['phase']
    if phase == 'prepared'
      probe('config2', 'apply hcf, wait to end', :observe, expect_session: true) do
        v = rec_view(prof('apply', s, 'operation' => op)); v.merge('settled' => settle(op, %w[prepared applying], 200))
      end
      probe('config2', 'readiness while active', :observe, expect_session: true) { r = raw('simulator', 'readiness', '--simulator-udid', @sim)['data'] || {}; { 'can_run' => r['can_run'], 'own' => (r['ownership'] || []).map { |o| [o['source'], o['state']] } } }
      probe('config2', 'remote press while profile active', :observe, expect_session: true) { press_raw(s, 'down') }
      probe('config2', 'restore, wait to end', :observe, expect_session: true) do
        v = rec_view(prof('restore', s, 'operation' => op)); v.merge('settled' => settle(op, %w[active restoring], 200))
      end
      op2 = nil
      probe('config2', 'inspect again: value equals original', :observe, expect_session: true) do
        v = rec_view(prof('inspect', s, 'profile_json' => JSON.generate(AccessibilityProfileHCF))); op2 = v['id']
        st = op2 && settle(op2, %w[inspecting], 200)
        before = op_record(op)['entries'].first
        { 'original' => before && before[1], 'now' => st && st['entries'].first, 'settled' => st }
      end
    else
      probe('config2', "inspect did not prepare (phase #{phase})", :observe, expect_session: true) { op && op_record(op) }
    end
    close(s)
  end

  # Reset edge cases while restoration is owed: cancel, disconnect, new-session restore.
  def group_config3
    connect_session; s = @session
    wait_state(s, 120) { |x| x == 'ready' }
    op = rec_view(prof('inspect', s, 'profile_json' => JSON.generate(AccessibilityProfileHCF)))['id']
    raise 'inspect did not prepare' unless settle(op, %w[inspecting], 200)['phase'] == 'prepared'
    prof('apply', s, 'operation' => op)
    raise 'apply did not activate' unless settle(op, %w[prepared applying], 200)['phase'] == 'active'
    probe('config3', 'active: configuration cancel (CLI)', :observe, expect_session: true) { raw('configuration', 'cancel').merge('record' => op_record(op)) }
    probe('config3', 'active: MCP profile_cancel', :observe, expect_session: true) { mcall('system_configuration.profile_cancel').merge('record' => op_record(op)) }
    probe('config3', 'active: disconnect the owning session', :observe, expect_session: true) do
      d = raw('simulator', 'remote', 'disconnect', '--simulator-udid', @sim, '--session', s)
      sleep 3
      { 'disconnect' => d['success'], 'error' => d['error'], 'sessionState' => state_of(s), 'record' => op_record(op) }
    end
    probe('config3', 'after disconnect: readiness', :observe, expect_session: true) { r = raw('simulator', 'readiness', '--simulator-udid', @sim)['data'] || {}; { 'can_run' => r['can_run'], 'own' => (r['ownership'] || []).map { |o| [o['source'], o['state']] } } }
    s2 = nil
    probe('config3', 'after disconnect: connect a new session', :observe, expect_session: true) do
      close(s) unless state_of(s) == 'closed'
      r = connect_session; s2 = @session
      st, = wait_state(s2, 120) { |x| x == 'ready' } if s2
      { 'connect' => r['success'], 'error' => r['error'], 'state' => st }
    end
    if s2
      probe('config3', 'new session: inspect a new profile (debt owed)', :observe, expect_session: true) { rec_view(prof('inspect', s2, 'profile_json' => JSON.generate(AccessibilityProfileBold))) }
      probe('config3', 'new session: restore old operation', :observe, expect_session: true) do
        v = rec_view(prof('restore', s2, 'operation' => op)); v.merge('settled' => settle(op, %w[active restoring], 200))
      end
    end
    if op_record(op)['phase'] != 'restored'
      probe('config3', 'fallback: restore from the original session id', :observe, expect_session: true) do
        v = rec_view(prof('restore', s, 'operation' => op)); v.merge('settled' => settle(op, %w[active restoring], 200))
      end
    end
    probe('config3', 'final check: inspect hcf shows standard', :observe, expect_session: true) do
      ses = @session || s
      o = rec_view(prof('inspect', ses, 'profile_json' => JSON.generate(AccessibilityProfileHCF)))['id']
      o ? settle(o, %w[inspecting], 200) : 'no inspect'
    end
    close(@session) if @session
  end

  # ---------------------------------------------------------------- diagnostics against known bad states
  # Runs every read-only diagnostic. Saves each full output. Returns which outputs name the problem (keyword match).
  def diag_all(label, session, keywords)
    dir = File.join(@out, 'diag-' + label); Dir.mkdir(dir) unless Dir.exist?(dir)
    outs = {
      'cli status' => raw('status'), 'cli doctor' => raw('doctor'),
      'readiness' => raw('simulator', 'readiness', '--simulator-udid', @sim),
      'mcp diagnostics.summary' => mcall('diagnostics.summary'), 'mcp observation.status' => mcall('observation.status'),
      'mcp control.status' => mcall('control.status'),
      'configuration status' => raw('configuration', 'status')
    }
    outs['remote diagnostics'] = raw('simulator', 'remote', 'diagnostics', '--simulator-udid', @sim, '--session', session) if session
    outs['remote status'] = raw('simulator', 'remote', 'status', '--simulator-udid', @sim, '--session', session) if session
    if @enroll && File.exist?(@enroll)
      outs['sdk doctor'] = raw('sdk', 'doctor', '--endpoint', @endpoint, '--enrollment', @enroll)
      outs['sdk snapshot issues'] = snapshot_raw.tap { |r| r['data'] = { 'issues' => r.dig('data', 'issues'), 'fresh' => r.dig('data', 'fresh'), 'controlEventGap' => r.dig('data', 'controlEventGap') } }
    end
    re = Regexp.new(keywords, Regexp::IGNORECASE)
    outs.map do |name, r|
      text = JSON.generate(r['data'] || r['error'] || {})
      File.write(File.join(dir, name.tr(' .', '__') + '.json'), JSON.pretty_generate(r))
      hits = text.scan(re).map(&:downcase).tally
      [name, { 'ok' => r['success'], 'bytes' => text.bytesize, 'ms' => r['ms'], 'hits' => hits }]
    end.to_h
  end

  def group_diag
    probe('diag', 'S0 clean idle: diagnostics', :observe) { diag_all('S0-clean', nil, 'evict|gap|foreground|not running|terminated|owed|restore_failed|high_contrast|storm|rate') }
    restart(FIXTURE_ARGS, WATCH)
    probe('diag', 'S1 event storm (poll 0.1 s for 3 s): diagnostics', :observe) do
      t0 = Process.clock_gettime(Process::CLOCK_MONOTONIC); a = seq
      get('/device') while Process.clock_gettime(Process::CLOCK_MONOTONIC) - t0 < 3
      { 'eventsIn3s' => seq - a, 'diag' => diag_all('S1-storm', nil, 'evict|gap|drop|rate|storm|register|lifetime') }
    end
    connect_session; s = @session
    wait_state(s, 120) { |x| x == 'ready' }
    probe('diag', 'S2 Fixture closed, session ready: diagnostics', :observe, expect_session: true) do
      system('xcrun', 'simctl', 'terminate', @sim, @bundle); sleep 1; @launched = false
      diag_all('S2-fixture-closed', s, 'foreground|not running|terminated|exited|unavailable|backboard|headboard|frontmost')
    end
    probe('diag', 'S2b abandoned client: session after 90 s idle', :observe, expect_session: true) do
      st = [[0, state_of(s)]]
      [30, 60, 90].each { |t| sleep 30; st << [t, state_of(s)] }
      { 'states' => st, 'pressAfter90s' => press_raw(s, 'down').dig('data', 'state') }
    end
    close(s)
    group_diag3
  end

  # S3: the C1 sequence (apply, cancel, cancel, disconnect), diagnostics, then repair.
  def group_diag3
    restart(FIXTURE_ARGS, WATCH)
    connect_session; s = @session
    wait_state(s, 120) { |x| x == 'ready' }
    op = rec_view(prof('inspect', s, 'profile_json' => JSON.generate(AccessibilityProfileHCF)))['id']
    if op && settle(op, %w[inspecting], 200)['phase'] == 'prepared'
      prof('apply', s, 'operation' => op)
      settle(op, %w[prepared applying], 200)
      raw('configuration', 'cancel'); mcall('system_configuration.profile_cancel'); sleep 2
      raw('simulator', 'remote', 'disconnect', '--simulator-udid', @sim, '--session', s)
      wait_state(s, 60) { |x| x == 'closed' }; @session = nil
      probe('diag', 'S3 restore owed after cancel x2 + disconnect: diagnostics', :observe) do
        { 'record' => op_record(op), 'diag' => diag_all('S3-restore-owed', nil, 'owed|restore_failed|pending|high_contrast|cleanup|retained|cancelled') }
      end
      probe('diag', 'S3 teardown-check settings', :observe) { raw('simulator', 'teardown-check', '--simulator-udid', @sim, '--variant', 'settings', limit: 120) }
      probe('diag', 'S3 repair: restore from a new session', :observe, expect_session: true) do
        connect_session; s2 = @session; wait_state(s2, 120) { |x| x == 'ready' }
        prof('restore', s2, 'operation' => op)
        v = settle(op, %w[active restoring restore_failed], 200)
        o = rec_view(prof('inspect', s2, 'profile_json' => JSON.generate(AccessibilityProfileHCF)))['id']
        { 'restore' => v, 'verify' => o && settle(o, %w[inspecting], 200)['entries'] }
      end
      close(@session) if @session
    else
      probe('diag', 'S3 skipped: inspect did not prepare', :observe, expect_session: true) { op && op_record(op) }
      close(s)
    end
  ensure
    @mcp&.close; @mcp = nil
  end

  # Press spacing with 1 aatv process for each press (the MCP client is not safe for threads).
  def group_rate
    restart(FIXTURE_ARGS, WATCH)
    connect_session; s = @session
    wait_state(s, 120) { |x| x == 'ready' }
    probe('rate', 'press spacing (CLI processes started at each gap)', :observe, expect_session: true) do
      [0, 100, 200, 300, 400, 600].map do |gap|
        rs = %w[right left right left right left].map { |b| t = Thread.new { press_raw(s, b) }; sleep gap / 1000.0; t }.map(&:value)
        sleep 1.5
        { 'gapMs' => gap, 'delivered' => rs.count { |r| r.dig('data', 'state') == 'delivered' },
          'errors' => rs.map { |r| r['error'] && r['error']['code'] }.compact.tally }
      end
    end
    probe('rate', 'MCP sequential press: time between delivered presses', :observe, expect_session: true) do
      t = []; rs = %w[right left].cycle.first(10).map { |b| r = mcall('simulator.remote', 'action' => 'press', 'simulator_udid' => @sim, 'session' => s, 'button' => b); t << Process.clock_gettime(Process::CLOCK_MONOTONIC); r }
      { 'delivered' => rs.count { |r| (r['data'] || {})['state'] == 'delivered' }, 'gapsMs' => t.each_cons(2).map { |a, b| ((b - a) * 1000).round } }
    end
    close(s)
  ensure
    @mcp&.close; @mcp = nil
  end

  # ---------------------------------------------------------------- exploration caps and control
  def ex_start(s, args)
    mcall('exploration.start', { 'simulator_udid' => @sim, 'session' => s, 'fixture_url' => FX, 'policy_version' => 'fixture-directional-v1' }.merge(args), timeout: 60)
  end

  def ex_id(r)
    d = r['data'] || {}
    d['session'] || d['sessionID'] || d['explorationSession'] || d.dig('status', 'session') || d['id']
  end

  def ex_status(id)
    d = (mcall('exploration.status', 'session' => id)['data'] || {})
    keep = %w[state status phase outcome reason stopReason terminalReason inputCount inputs inputsUsed deliveredInputs statesVisited states elapsedMilliseconds durationMs]
    d.select { |k, _| keep.include?(k) }.merge('metrics' => (d['metrics'] || {}).select { |k, _| k =~ /input|state|elapsed|duration|reposition/i }, 'keys' => d.keys.first(30))
  end

  def ex_wait(id, seconds)
    t0 = Process.clock_gettime(Process::CLOCK_MONOTONIC); last = nil
    while Process.clock_gettime(Process::CLOCK_MONOTONIC) - t0 < seconds
      last = mcall('exploration.wait', { 'session' => id, 'timeout_ms' => 20_000 }, timeout: 40)
      st = JSON.generate(last['data'] || {})
      break if st =~ /"(completed|cancelled|canceled|failed|stopped|budget_exhausted|terminal|finished|succeeded)"/i
    end
    { 'waitedS' => (Process.clock_gettime(Process::CLOCK_MONOTONIC) - t0).round(1), 'status' => ex_status(id) }
  end

  def remote_seq(s)
    raw('simulator', 'remote', 'status', '--simulator-udid', @sim, '--session', s).dig('data', 'sequence')
  end

  def group_explore
    restart(FIXTURE_ARGS, WATCH)
    connect_session; s = @session
    wait_state(s, 120) { |x| x == 'ready' }
    probe('explore', 'unknown policy', :refuse, expect_session: true) { ex_start(s, 'policy_version' => 'no-such-policy', 'max_inputs' => 3) }
    probe('explore', 'wrong session UUID', :refuse, expect_session: true) { ex_start(fake, 'max_inputs' => 3) }
    id = nil
    probe('explore', 'max_inputs 5: stops at 5', :observe, expect_session: true) do
      q0 = remote_seq(s); r = ex_start(s, 'max_inputs' => 5, 'max_duration_ms' => 120_000); id = ex_id(r)
      w = id ? ex_wait(id, 150) : nil
      { 'start' => r['success'] ? (r['data'] || {}).keys.first(12) : r['error'], 'id' => id, 'wait' => w, 'remoteSeqDelta' => (remote_seq(s).to_i - q0.to_i) }
    end
    probe('explore', 'export to new dir, then same dir again', :observe, expect_session: true) do
      d = @out + '/explore-export'
      a = mcall('exploration.export', 'session' => id, 'output_dir' => d)
      b = mcall('exploration.export', 'session' => id, 'output_dir' => d)
      { 'first' => a['success'] || a['error'], 'second' => b['success'] || b['error'], 'files' => Dir.exist?(d) ? Dir.children(d).first(10) : nil }
    end if id
    probe('explore', 'max_duration_ms 1000 with max_inputs 2000', :observe, expect_session: true) do
      q0 = remote_seq(s); t0 = Time.now; r = ex_start(s, 'max_inputs' => 2000, 'max_duration_ms' => 1000); i = ex_id(r)
      w = i ? ex_wait(i, 60) : nil
      { 'id' => i, 'error' => r['error'], 'wallS' => (Time.now - t0).round(1), 'wait' => w, 'remoteSeqDelta' => remote_seq(s).to_i - q0.to_i }
    end
    probe('explore', 'max_states 2', :observe, expect_session: true) do
      q0 = remote_seq(s); r = ex_start(s, 'max_inputs' => 50, 'max_states' => 2, 'max_duration_ms' => 120_000); i = ex_id(r)
      { 'id' => i, 'error' => r['error'], 'wait' => i ? ex_wait(i, 150) : nil, 'remoteSeqDelta' => remote_seq(s).to_i - q0.to_i }
    end
    pid = nil
    probe('explore', 'start paused, step x2, resume, pause, cancel', :observe, expect_session: true) do
      q0 = remote_seq(s); r = ex_start(s, 'max_inputs' => 40, 'max_duration_ms' => 300_000, 'start_paused' => true); pid = ex_id(r)
      out = { 'id' => pid, 'error' => r['error'] }
      if pid
        sleep 3; out['afterStart'] = ex_status(pid); out['seqAfterStart'] = remote_seq(s).to_i - q0.to_i
        2.times { |k| st = mcall('exploration.step', 'session' => pid); sleep 3; out["step#{k + 1}"] = [st['success'] || st['error'], remote_seq(s).to_i - q0.to_i] }
        out['resume'] = mcall('exploration.resume', 'session' => pid)['success']; sleep 3
        out['seqAfterResume3s'] = remote_seq(s).to_i - q0.to_i
        out['pause'] = mcall('exploration.pause', 'session' => pid)['success']; sleep 3
        a = remote_seq(s).to_i; sleep 3; out['seqDuringPause3s'] = remote_seq(s).to_i - a
        out['pausedStatus'] = ex_status(pid)
        out['manualPressWhilePaused'] = press_raw(s, 'down').then { |x| x.dig('data', 'state') || (x['error'] || {})['code'] }
        out['secondStartWhileOwned'] = ex_start(s, 'max_inputs' => 3)['error'].to_s[0, 160]
        out['cancel'] = mcall('exploration.cancel', 'session' => pid)['success']; sleep 2
        a = remote_seq(s).to_i; sleep 3; out['seqAfterCancel3s'] = remote_seq(s).to_i - a
        out['final'] = ex_status(pid)
        out['stepAfterCancel'] = mcall('exploration.step', 'session' => pid)['error'].to_s[0, 160]
        out['resumeAfterCancel'] = mcall('exploration.resume', 'session' => pid)['error'].to_s[0, 160]
      end
      out
    end
    probe('explore', 'cancel while running: inputs stop', :observe, expect_session: true) do
      q0 = remote_seq(s); r = ex_start(s, 'max_inputs' => 200, 'max_duration_ms' => 300_000); i = ex_id(r)
      sleep 6; before = remote_seq(s).to_i - q0.to_i
      c = mcall('exploration.cancel', 'session' => i); t0 = Time.now; sleep 1
      a = remote_seq(s).to_i; sleep 4
      { 'id' => i, 'inputsBeforeCancel' => before, 'cancel' => c['success'] || c['error'], 'inputsAfterCancel4s' => remote_seq(s).to_i - a, 'final' => i && ex_status(i) }
    end
    probe('explore', 'manual press while exploration runs', :observe, expect_session: true) do
      r = ex_start(s, 'max_inputs' => 30, 'max_duration_ms' => 120_000); i = ex_id(r); sleep 3
      pr = press_raw(s, 'up')
      mcall('exploration.cancel', 'session' => i); ex_wait(i, 30) if i
      { 'press' => pr.dig('data', 'state') || (pr['error'] || {})['message'].to_s[0, 160] }
    end
    close(s)
  ensure
    @mcp&.close; @mcp = nil
  end

  # Exploration caps on the Fixture's own oracle scene (HTTP focus report, no SDK enrollment).
  def group_explore2
    probe('explore2', 'fixture launch --scene oracle', :observe) { raw('fixture', 'launch', '--simulator-udid', @sim, '--scene', 'oracle') }
    @launched = true
    sleep 3
    probe('explore2', 'fixture state', :observe) { get('/state') }
    connect_session; s = @session
    wait_state(s, 120) { |x| x == 'ready' }
    pick = ->(w) { o = (w || {}).dig('status', 'outcome') || {}; o.slice('stopReason', 'totalInputsSent', 'exploratoryInputsSent', 'repositioningInputsSent', 'discoveredStateCount', 'verifiedEdgeCount', 'elapsedMilliseconds', 'currentAttemptFailure') }
    [['max_inputs 5', { 'max_inputs' => 5, 'max_duration_ms' => 120_000 }],
     ['max_states 2', { 'max_inputs' => 60, 'max_states' => 2, 'max_duration_ms' => 120_000 }],
     ['max_repositioning_inputs 0', { 'max_inputs' => 30, 'max_repositioning_inputs' => 0, 'max_duration_ms' => 120_000 }],
     ['fixture-explore-v1, max_inputs 8', { 'policy_version' => 'fixture-explore-v1', 'max_inputs' => 8, 'max_duration_ms' => 120_000 }]].each do |name, args|
      probe('explore2', name, :observe, expect_session: true) do
        r = ex_start(s, args); i = ex_id(r)
        w = i ? ex_wait(i, 150) : nil
        { 'id' => i, 'error' => r['error'], 'outcome' => pick.(w) }
      end
    end
    probe('explore2', 'long run, cancel after 5 s', :observe, expect_session: true) do
      r = ex_start(s, 'max_inputs' => 500, 'max_duration_ms' => 300_000); i = ex_id(r); sleep 5
      c = mcall('exploration.cancel', 'session' => i); a = Time.now
      w = ex_wait(i, 60)
      { 'cancel' => c['success'], 'toTerminalS' => (Time.now - a).round(1), 'outcome' => pick.(w), 'state' => w.dig('status', 'state') }
    end
    probe('explore2', 'export: new file, then same file', :observe, expect_session: true) do
      st = mcall('exploration.status')['data'] || {}
      src = st.dig('outcome', 'traceExportPath')
      d = @out + '/trace-copy.json'
      a = mcall('exploration.export', 'source' => src, 'destination' => d); b = mcall('exploration.export', 'source' => src, 'destination' => d)
      c = mcall('exploration.export', 'source' => src, 'destination' => '/etc/qa666-trace.json')
      { 'src' => src && File.basename(src), 'first' => a['success'] || a['error'], 'second' => b['success'] || b['error'], 'outsideWorkspace' => c['success'] || c['error'],
        'bytes' => File.exist?(d) ? File.size(d) : nil, 'srcBytes' => src && File.exist?(src) ? File.size(src) : nil }
    end
    close(s)
  ensure
    @mcp&.close; @mcp = nil
  end

  # ---------------------------------------------------------------- emergency stop in each phase
  def group_estop
    probe('estop', 'idle: emergency stop', :observe) { mcall('control.emergency_stop') }
    restart(FIXTURE_ARGS, WATCH)
    connect_session; s = @session
    wait_state(s, 120) { |x| x == 'ready' }
    probe('estop', 'ready session: emergency stop, then press', :observe, expect_session: true) do
      e = mcall('control.emergency_stop'); sleep 2
      { 'ack' => e['success'], 'data' => JSON.generate(e['data'])[0, 300], 'sessionState' => state_of(s), 'press' => press_raw(s, 'right').then { |x| x.dig('data', 'state') || (x['error'] || {})['code'] } }
    end
    probe('estop', 'exploration running: emergency stop', :observe, expect_session: true) do
      s = @session if state_of(s) == 'closed' && (connect_session && wait_state(@session, 120) { |x| x == 'ready' })
      s = @session
      q0 = remote_seq(s); r = ex_start(s, 'max_inputs' => 200, 'max_duration_ms' => 300_000); i = ex_id(r); sleep 5
      e = mcall('control.emergency_stop'); sleep 1; a = remote_seq(s).to_i; sleep 4
      { 'id' => i, 'inputsBefore' => a - q0.to_i, 'inputsAfter4s' => remote_seq(s).to_i - a, 'ack' => e['success'], 'explore' => i && ex_status(i), 'sessionState' => state_of(s) }
    end
    s = @session if @session
    if state_of(s) != 'ready'
      close(s) rescue nil
      connect_session; s = @session; wait_state(s, 120) { |x| x == 'ready' }
    end
    probe('estop', 'configuration applying: emergency stop', :observe, expect_session: true) do
      op = rec_view(prof('inspect', s, 'profile_json' => JSON.generate(AccessibilityProfileHCF)))['id']
      next { 'skip' => 'inspect failed' } unless op && settle(op, %w[inspecting], 200)['phase'] == 'prepared'
      prof('apply', s, 'operation' => op); sleep 3
      mid = op_record(op)['phase']
      e = mcall('control.emergency_stop'); sleep 2
      after = settle(op, %w[applying restoring], 200)
      @estop_op = op
      { 'phaseAtStop' => mid, 'ack' => e['success'], 'after' => after, 'readiness' => (r = raw('simulator', 'readiness', '--simulator-udid', @sim)['data'] || {}; [r['can_run'], (r['ownership'] || []).map { |o| o['state'] }]) }
    end
    probe('estop', 'after stop: repair and verify focus style', :observe, expect_session: true) do
      op = @estop_op
      next { 'skip' => true } unless op
      unless state_of(s) == 'ready'
        close(s) rescue nil; connect_session; s = @session; wait_state(s, 120) { |x| x == 'ready' }
      end
      v = op_record(op)
      v = (prof('restore', s, 'operation' => op); settle(op, %w[active restoring restore_failed], 200)) if v['pending'] && !v['pending'].empty?
      o = rec_view(prof('inspect', s, 'profile_json' => JSON.generate(AccessibilityProfileHCF)))['id']
      { 'record' => v, 'verify' => o && settle(o, %w[inspecting], 200)['entries'] }
    end
    close(@session) if @session
  ensure
    @mcp&.close; @mcp = nil
  end

  # ---------------------------------------------------------------- holds and recordings
  def group_hold
    restart(FIXTURE_ARGS, WATCH)
    connect_session; s = @session
    wait_state(s, 120) { |x| x == 'ready' }
    hold = ->(b, ms) { raw('simulator', 'remote', 'hold', '--simulator-udid', @sim, '--session', s, '--button', b, '--duration-ms', ms.to_s) }
    probe('hold', 'hold right 2000 ms: focus moves', :observe, expect_session: true) do
      f0 = snap_view['focus']; t0 = Time.now; r = hold.('right', 2000); el = ((Time.now - t0) * 1000).round; sleep 1
      { 'state' => r.dig('data', 'state') || (r['error'] || {})['code'], 'cliMs' => el, 'focusBefore' => f0, 'focusAfter' => snap_view['focus'] }
    end
    probe('hold', 'hold left 100 ms', :observe, expect_session: true) { r = hold.('left', 100); sleep 1; { 'state' => r.dig('data', 'state'), 'focus' => snap_view['focus'] } }
    probe('hold', 'press during a 2000 ms hold', :observe, expect_session: true) do
      t = Thread.new { hold.('left', 2000) }; sleep 0.5
      pr = press_raw(s, 'right'); h = t.value
      { 'hold' => h.dig('data', 'state') || (h['error'] || {})['code'], 'press' => pr.dig('data', 'state') || (pr['error'] || {})['code'] }
    end
    probe('hold', 'disconnect during a 2000 ms hold', :observe) do
      t = Thread.new { hold.('right', 2000) }; sleep 0.5
      d = raw('simulator', 'remote', 'disconnect', '--simulator-udid', @sim, '--session', s); h = t.value
      st, seen = wait_state(s, 60) { |x| x == 'closed' }
      out = { 'hold' => h.dig('data', 'state') || (h['error'] || {})['code'], 'disconnect' => d['success'], 'state' => st, 'seen' => seen }
      out['recovery'] = close(s) unless st == 'closed'
      @session = nil; out
    end
    connect_session; s = @session
    wait_state(s, 120) { |x| x == 'ready' }
    rid = SecureRandom.uuid.upcase
    v = ->(a, extra = {}) { mcall("record.video.#{a}", { 'simulator_udid' => @sim, 'session_id' => s, 'recording_id' => rid }.merge(extra), timeout: 60) }
    probe('hold', 'video: duration 301 s', :refuse, expect_session: true) { v.('start', 'duration_seconds' => 301, 'recording_id' => fake) }
    probe('hold', 'video: stop before start', :observe, expect_session: true) { v.('stop', 'recording_id' => fake) }
    probe('hold', 'video: start 5 s', :observe, expect_session: true) { v.('start', 'duration_seconds' => 5) }
    probe('hold', 'video: start same id again', :refuse, expect_session: true) { v.('start', 'duration_seconds' => 5) }
    probe('hold', 'video: 2nd recording at once', :observe, expect_session: true) { v.('start', 'duration_seconds' => 5, 'recording_id' => fake) }
    probe('hold', 'video: status after 8 s', :observe, expect_session: true) { sleep 8; v.('status') }
    probe('hold', 'video: inspect', :observe, expect_session: true) { v.('inspect') }
    rid2 = SecureRandom.uuid.upcase
    probe('hold', 'video: start 30 s, then disconnect session', :observe) do
      a = v.('start', 'duration_seconds' => 30, 'recording_id' => rid2); sleep 3
      raw('simulator', 'remote', 'disconnect', '--simulator-udid', @sim, '--session', s); st, = wait_state(s, 60) { |x| x == 'closed' }
      sleep 2; @session = nil
      { 'start' => a['success'] || a['error'], 'sessionState' => st, 'status' => v.('status', 'recording_id' => rid2) }
    end
  ensure
    @mcp&.close; @mcp = nil
  end

  # ---------------------------------------------------------------- limits
  def group_limits
    restart(FIXTURE_ARGS, WATCH)
    connect_session; s = @session
    wait_state(s, 120) { |x| x == 'ready' }
    probe('limits', 'press spacing: rateLimited count by interval', :observe, expect_session: true) do
      [0, 100, 200, 300, 500].map do |gap|
        rs = %w[right left right left right left].map do |b|
          t = Thread.new { mcall('simulator.remote', 'action' => 'press', 'simulator_udid' => @sim, 'session' => s, 'button' => b) }
          sleep gap / 1000.0; t
        end.map(&:value)
        sleep 1
        { 'gapMs' => gap, 'delivered' => rs.count { |r| (r['data'] || {})['state'] == 'delivered' }, 'errors' => rs.map { |r| r['error'] }.compact.map { |e| e.to_s[0, 60] }.tally }
      end
    end
    probe('limits', '60 sequential presses in 1 session (MCP)', :observe, expect_session: true) do
      a = seq
      rs = %w[right left].cycle.first(60).map { |b| mcall('simulator.remote', 'action' => 'press', 'simulator_udid' => @sim, 'session' => s, 'button' => b) }
      sleep 1
      snap = snapshot_raw['data'] || {}
      ev = snap['events'] || []
      { 'delivered' => rs.count { |r| (r['data'] || {})['state'] == 'delivered' }, 'firstFailAt' => rs.index { |r| (r['data'] || {})['state'] != 'delivered' },
        'errors' => rs.map { |r| r['error'] }.compact.map { |e| e.to_s[0, 80] }.tally, 'fixtureEvents' => seq - a,
        'snapshotWindowEvents' => ev.size, 'focusEventsInWindow' => ev.count { |e| e['kind'] == 'focus' }, 'focus' => snap['currentFocusID'], 'sessionState' => state_of(s) }
    end
    probe('limits', 'sdk events paging edge cases', :observe, expect_session: true) do
      ev = ->(*a) { r = raw('sdk', 'events', '--endpoint', @endpoint, '--enrollment', @enroll, *a); [r['success'], r['error'] ? r['error']['code'] : ((r['data'] || {})['events'] || []).size] }
      { 'limit0' => ev.('--limit', '0'), 'limit101' => ev.('--limit', '101'), 'limit100' => ev.('--limit', '100'),
        'offsetHugeNoSha' => ev.('--offset', '999999999'), 'offsetWrongSha' => ev.('--offset', '10', '--sha256', '0' * 64) }
    end
    close(s)
    probe('limits', '6 MCP helpers at once, 5 readiness reads each', :observe) do
      ths = Array.new(6) do
        Thread.new do
          c = TTRMCPClient.new(File.join(File.dirname(@cli), 'tvtestrig-mcp'), project: @root)
          begin
            c.start
            Array.new(5) { t0 = Time.now; r = c.call('simulator.readiness', { 'simulator_udid' => @sim }); [r['error'].nil? && r.dig('result', 'isError') != true, ((Time.now - t0) * 1000).round] }
          rescue => e
            [[false, e.message[0, 80]]]
          ensure
            c.close
          end
        end
      end
      rs = ths.flat_map(&:value)
      { 'ok' => rs.count(&:first), 'of' => rs.size, 'maxMs' => rs.map(&:last).grep(Integer).max, 'errors' => rs.reject(&:first).map(&:last).uniq }
    end
    probe('limits', 'trace and collect bounds', :observe) do
      { 'trace0' => raw('logs', 'trace', 'start', '--seconds', '0')['success'], 'trace901' => raw('logs', 'trace', 'start', '--seconds', '901')['success'],
        'collect901' => raw('diagnostics', 'collect', '--seconds', '901', '--output', @out + '/collect-901')['success'],
        'collectExistingDir' => raw('diagnostics', 'collect', '--seconds', '5', '--output', @out)['error'],
        'collect5' => (r = raw('diagnostics', 'collect', '--seconds', '5', '--output', @out + '/collect-5', limit: 90); [r['success'], r['ms'], r['error'] && r['error']['code']]),
        'collectBytes' => Dir.exist?(@out + '/collect-5') ? `du -sk #{@out}/collect-5`.to_i : nil }
    end
  end

  def seen_any?(_x)
    true
  end

  # ---------------------------------------------------------------- Fixture resets, Top Shelf and scene mutation
  FX = 'http://127.0.0.1:8080'.freeze

  def evidence
    r = get('/diagnostics/benchmark-evidence')
    r.slice('enabled', 'dropped', 'sequence').merge('activations' => (r['activations'] || []).size,
                                                     'consistent' => r['dropped'] == 0 && r['sequence'] == (r['activations'] || []).size)
  rescue => e
    { 'error' => e.message }
  end

  def snap_view
    d = snapshot_raw['data'] || {}
    { 'fresh' => d['fresh'], 'runID' => d['runID'], 'focus' => d['currentFocusID'], 'elements' => (d['elements'] || []).size,
      'issues' => (d['issues'] || []).map { |i| i['code'] } }
  end

  def group_reset
    restart(FIXTURE_ARGS, WATCH)
    run0 = @run
    connect_session; s = @session
    wait_state(s, 120) { |x| x == 'ready' }
    probe('reset', 'activate Watchlist (right, select)', :observe, expect_session: true) do
      a = press_raw(s, 'right').dig('data', 'state'); sleep 0.5
      b = press_raw(s, 'select').dig('data', 'state'); sleep 1
      { 'presses' => [a, b], 'evidence' => evidence, 'snapshot' => snap_view }
    end
    probe('reset', 'fixture reset (POST /reset)', :observe, expect_session: true) { raw('fixture', 'reset', '--fixture-url', FX) }
    probe('reset', 'after reset: evidence, state, SDK', :observe, expect_session: true) do
      sleep 1
      { 'evidence' => evidence, 'state' => (get('/state') rescue $!.message), 'snapshot' => snap_view, 'sameRun' => @run == run0 }
    end
    probe('reset', 'after reset: press down, then SDK focus', :observe, expect_session: true) do
      st = press_raw(s, 'down').dig('data', 'state'); sleep 0.8
      { 'press' => st, 'snapshot' => snap_view, 'evidence' => evidence }
    end
    probe('reset', '3 resets in 0.3 s', :observe, expect_session: true) do
      rs = Array.new(3) { Thread.new { raw('fixture', 'reset', '--fixture-url', FX) } }.map(&:value)
      sleep 1
      { 'ok' => rs.count { |r| r['success'] }, 'errors' => rs.map { |r| r['error'] }.compact.uniq, 'snapshot' => snap_view }
    end
    probe('reset', 'reset racing a select press', :observe, expect_session: true) do
      t = [Thread.new { press_raw(s, 'select') }, Thread.new { sleep 0.1; raw('fixture', 'reset', '--fixture-url', FX) }].map(&:value)
      sleep 1
      { 'press' => t[0].dig('data', 'state') || t[0]['error'], 'reset' => t[1]['success'], 'evidence' => evidence, 'snapshot' => snap_view }
    end
    probe('reset', 'fixture reset: non-loopback URL', :refuse, expect_session: true) { raw('fixture', 'reset', '--fixture-url', 'http://192.0.2.1:8080') }
    probe('reset', 'fixture reset: URL with path', :refuse, expect_session: true) { raw('fixture', 'reset', '--fixture-url', FX + '/reset') }
    # Top Shelf configuration and its reset.
    probe('reset', 'top-shelf status', :observe, expect_session: true) { raw('fixture', 'top-shelf', 'status', '--fixture-url', FX) }
    probe('reset', 'top-shelf set solid 112233', :observe, expect_session: true) { raw('fixture', 'top-shelf', 'set', '--fixture-url', FX, '--background', 'solid', '--color', '112233', '--seed', '7') }
    probe('reset', 'top-shelf status after set', :observe, expect_session: true) { raw('fixture', 'top-shelf', 'status', '--fixture-url', FX) }
    probe('reset', 'top-shelf set: color GGGGGG', :refuse, expect_session: true) { raw('fixture', 'top-shelf', 'set', '--fixture-url', FX, '--background', 'solid', '--color', 'GGGGGG', '--seed', '1') }
    probe('reset', 'top-shelf set: seed 2^64', :refuse, expect_session: true) { raw('fixture', 'top-shelf', 'set', '--fixture-url', FX, '--background', 'checker', '--color', '000000', '--seed', '18446744073709551616') }
    probe('reset', 'top-shelf set: background plaid', :refuse, expect_session: true) { raw('fixture', 'top-shelf', 'set', '--fixture-url', FX, '--background', 'plaid', '--color', '000000', '--seed', '1') }
    probe('reset', 'top-shelf reset', :observe, expect_session: true) { raw('fixture', 'top-shelf', 'reset', '--fixture-url', FX) }
    probe('reset', 'top-shelf reset twice', :observe, expect_session: true) { raw('fixture', 'top-shelf', 'reset', '--fixture-url', FX) }
    probe('reset', 'top-shelf status after reset', :observe, expect_session: true) { raw('fixture', 'top-shelf', 'status', '--fixture-url', FX) }
    probe('reset', 'fixture reset does not reset Top Shelf?', :observe, expect_session: true) do
      raw('fixture', 'top-shelf', 'set', '--fixture-url', FX, '--background', 'gradient', '--color', 'AA0000', '--seed', '9')
      raw('fixture', 'reset', '--fixture-url', FX)
      st = raw('fixture', 'top-shelf', 'status', '--fixture-url', FX)
      raw('fixture', 'top-shelf', 'reset', '--fixture-url', FX)
      { 'statusAfterFixtureReset' => st['data'] }
    end
    # Scene mutation edge cases.
    m = ->(h) { raw('fixture', 'scene-mutation', '--fixture-url', FX, '--command-json', JSON.generate(h)) }
    base = { 'version' => 1, 'event_id' => fake, 'run_id' => @run, 'generation' => 1 }
    probe('reset', 'scene-mutation: malformed JSON', :refuse, expect_session: true) { raw('fixture', 'scene-mutation', '--fixture-url', FX, '--command-json', '{') }
    probe('reset', 'scene-mutation: observe, other run_id', :refuse, expect_session: true) { m.(base.merge('action' => 'observe', 'run_id' => fake)) }
    probe('reset', 'scene-mutation: observe, valid run, generation 1', :observe, expect_session: true) { m.(base.merge('action' => 'observe')) }
    probe('reset', 'scene-mutation: scroll offset 99999', :refuse, expect_session: true) { m.(base.merge('action' => 'scroll', 'target_id' => 'northstar.watch', 'offset' => [0, 99_999])) }
    probe('reset', 'scene-mutation: scroll offset NaN text', :refuse, expect_session: true) { raw('fixture', 'scene-mutation', '--fixture-url', FX, '--command-json', JSON.generate(base.merge('action' => 'scroll', 'target_id' => 'x')).sub('}', ',"offset":[NaN,1]}')) }
    probe('reset', 'scene-mutation: version 2', :refuse, expect_session: true) { m.(base.merge('action' => 'observe', 'version' => 2)) }
    probe('reset', 'scene-mutation: replace_content unknown target', :observe, expect_session: true) { m.(base.merge('action' => 'replace_content', 'target_id' => 'no.such.control', 'replacement_seed' => 3)) }
    probe('reset', 'scene-mutation: same event_id twice', :observe, expect_session: true) do
      e = base.merge('action' => 'observe', 'event_id' => fake)
      [m.(e), m.(e)].map { |r| r['success'] ? (r['data'] || {})['state'] || 'ok' : r['error'] }
    end
    probe('reset', 'interruption: malformed JSON', :refuse, expect_session: true) { raw('fixture', 'interruption', '--fixture-url', FX, '--command-json', '{"action":') }
    probe('reset', 'interruption: dismiss nothing presented', :observe, expect_session: true) { raw('fixture', 'interruption', '--fixture-url', FX, '--command-json', JSON.generate('version' => 1, 'action' => 'dismiss', 'run_id' => @run, 'event_id' => fake)) }
    probe('reset', 'final: state, evidence, SDK', :observe, expect_session: true) { { 'state' => (get('/state') rescue $!.message), 'evidence' => evidence, 'snapshot' => snap_view } }
    close(s)
  end

  # ---------------------------------------------------------------- session lifecycle (live remote session)
  def group_session
    restart(FIXTURE_ARGS, WATCH)
    # 1. Normal open and close.
    s1 = nil
    probe('session', 'connect', :accept, expect_session: true) { r = connect_session; s1 = @session; r }
    probe('session', 'status during start (reads)', :observe, expect_session: true) do
      Array.new(6) { |i| sleep 0.25 if i > 0; r = raw('simulator', 'remote', 'status', '--simulator-udid', @sim, '--session', s1); r['data'] ? r['data']['state'] : r['error'] }
    end
    probe('session', 'second connect while first is open', :refuse, expect_session: true) { r = raw('simulator', 'remote', 'connect', '--simulator-udid', @sim); @extra = r.dig('data', 'operationID'); r }
    probe('session', 'reaches ready within 120 s', :observe, expect_session: true) { s, seen = wait_state(s1, 120) { |x| x == 'ready' }; { 'state' => s, 'seen' => seen } }
    probe('session', 'press up on ready session', :accept, expect_session: true) { press_raw(s1, 'up') }
    probe('session', 'press with other session UUID while 1 is ready', :refuse, expect_session: true) { press_raw(fake, 'down') }
    probe('session', 'press with lowercase session UUID', :observe, expect_session: true) { press_raw(s1.downcase, 'down') }
    probe('session', 'readiness shows ownership while open', :observe, expect_session: true) { raw('simulator', 'readiness', '--simulator-udid', @sim) }
    probe('session', 'disconnect + close', :observe) { close(s1) }
    probe('session', 'press on closed session', :refuse) { press_raw(s1, 'up') }
    probe('session', 'disconnect closed session again', :observe) { raw('simulator', 'remote', 'disconnect', '--simulator-udid', @sim, '--session', s1) }
    close(@extra) if @extra
    # 2. Disconnect at once, while the session starts (lost-disconnect bug on a356aace).
    probe('session', 'disconnect while starting: 1 disconnect closes', :observe) do
      r = connect_session; s = @session
      d = raw('simulator', 'remote', 'disconnect', '--simulator-udid', @sim, '--session', s)
      st, seen = wait_state(s, 60) { |x| x == 'closed' }
      out = { 'connect' => r['success'], 'disconnect' => d['success'], 'disconnectError' => d['error'], 'state' => st, 'seen' => seen }
      out['recovery'] = close(s) unless st == 'closed'
      out['closedWithOneDisconnect'] = st == 'closed'
      @session = nil
      out
    end
    # 3. Press while starting.
    probe('session', 'press while starting', :observe, expect_session: true) do
      connect_session; s = @session
      r = press_raw(s, 'up')
      r.merge('stateAfter' => state_of(s))
    end
    probe('session', 'close after press-while-starting', :observe) { close(@session) }
  end

  # ---------------------------------------------------------------- races on a ready session
  def group_race
    restart(FIXTURE_ARGS, WATCH)
    connect_session; s = @session
    wait_state(s, 120) { |x| x == 'ready' }
    before = snapshot_raw.dig('data', 'currentFocusID')
    probe('race', '4 parallel presses (right)', :observe, expect_session: true) do
      rs = Array.new(4) { Thread.new { press_raw(s, 'right') } }.map(&:value)
      sleep 1
      { 'states' => rs.map { |r| r.dig('data', 'state') || r['error'] }, 'focusBefore' => before,
        'focusAfter' => snapshot_raw.dig('data', 'currentFocusID'), 'sessionState' => state_of(s) }
    end
    probe('race', 'press + snapshot + status at once', :observe, expect_session: true) do
      t = [Thread.new { press_raw(s, 'left') }, Thread.new { snapshot_raw }, Thread.new { raw('status') },
           Thread.new { raw('simulator', 'remote', 'status', '--simulator-udid', @sim, '--session', s) }].map(&:value)
      t.map { |r| r['success'] ? 'ok' : r['error'] }
    end
    probe('race', '10 presses back-to-back, no sleep', :observe, expect_session: true) do
      rs = %w[left right] * 5
      out = rs.map { |b| r = press_raw(s, b); [b, r.dig('data', 'state') || r['error'], r['ms']] }
      { 'results' => out, 'focusAfter' => snapshot_raw.dig('data', 'currentFocusID'), 'sessionState' => state_of(s) }
    end
    probe('race', 'disconnect racing a press', :observe) do
      t = [Thread.new { press_raw(s, 'right') }, Thread.new { sleep 0.05; raw('simulator', 'remote', 'disconnect', '--simulator-udid', @sim, '--session', s) }].map(&:value)
      st, seen = wait_state(s, 60) { |x| x == 'closed' }
      out = { 'press' => t[0].dig('data', 'state') || t[0]['error'], 'disconnect' => t[1]['success'] || t[1]['error'], 'state' => st, 'seen' => seen }
      out['recovery'] = close(s) unless st == 'closed'
      @session = nil
      out
    end
  end

  # ---------------------------------------------------------------- Fixture lifecycle under a session
  def group_fixture
    restart(FIXTURE_ARGS, WATCH)
    connect_session; s = @session
    wait_state(s, 120) { |x| x == 'ready' }
    probe('fixture', 'terminate Fixture during ready session', :observe, expect_session: true) do
      ok = system('xcrun', 'simctl', 'terminate', @sim, @bundle); sleep 1
      { 'terminated' => ok, 'sessionState' => state_of(s) }
    end
    probe('fixture', 'press with Fixture closed', :observe, expect_session: true) { press_raw(s, 'down').merge('sessionState' => state_of(s)) }
    probe('fixture', 'snapshot with Fixture closed', :refuse, expect_session: true) { snapshot_raw }
    probe('fixture', 'relaunch Fixture: time to fresh snapshot', :observe, expect_session: true) do
      @launched = false
      t0 = Process.clock_gettime(Process::CLOCK_MONOTONIC)
      restart(FIXTURE_ARGS, WATCH) { r = snapshot_raw; r['data'] if r['success'] && r.dig('data', 'fresh') && r.dig('data', 'runID') == @run }
      fresh_ms = ((Process.clock_gettime(Process::CLOCK_MONOTONIC) - t0) * 1000).round
      { 'freshMs' => fresh_ms, 'run' => @run, 'sessionState' => state_of(s) }
    end
    probe('fixture', 'press after relaunch on old session', :observe, expect_session: true) { press_raw(s, 'down').merge('sessionState' => state_of(s)) }
    probe('fixture', 'benchmark evidence after relaunch', :observe, expect_session: true) do
      r = get('/diagnostics/benchmark-evidence')
      r.slice('schemaVersion', 'enabled', 'dropped', 'sequence').merge('activations' => r['activations']&.size)
    rescue => e
      { 'error' => e.message }
    end
    probe('fixture', 'close session', :observe) { close(s) }
  end

  # ---------------------------------------------------------------- guarded routes (record, trial, tamper)
  # Joe, 2026-11-27: "keep testing. Yes" (routes, intents, simulator diagnose).
  # This group records and trials routes on a throwaway QA map. It never qualifies a route with a valid reviewer:
  # the only qualify call is on a route with 0 trials, where TTR must refuse.
  POLICY = 'fixture-directional-v1'

  def rt(*args, map: @map, session: @session, device: true)
    extra = ['--map-dir', map]
    extra += ['--simulator-udid', @sim, '--session', session] if device
    raw('route', *args, *extra, limit: 90)
  end

  def routes_view(r)
    ((r['data'] || {})['routes'] || []).map { |x| x.slice('id', 'qualification', 'actions').merge('trials' => (x['recentTrials'] || []).map { |t| t['outcome'] || t['result'] || t['state'] }) }
  end

  def oracle_focus
    raw('simulator', 'remote', 'snapshot', '--simulator-udid', @sim, '--session', @session).then do |r|
      d = r['data'] || {}
      d['focusedElementID'] || d.dig('focus', 'id') || d.dig('nativeFocus', 'id') || JSON.generate(d)[0, 200]
    end
  end

  def inputs_during
    a = remote_seq(@session).to_i
    r = yield
    r.merge('inputsSent' => remote_seq(@session).to_i - a)
  end

  def group_route
    @map = File.join(@root, '.local-work/qa666-runs', "maps-#{@run_tag ||= SecureRandom.hex(3)}")
    Dir.mkdir(@map, 0o700)
    probe('route', 'fixture launch --scene oracle (1 retry as TTR advises)', :accept) do
      a = raw('fixture', 'launch', '--simulator-udid', @sim, '--scene', 'oracle')
      a['success'] ? a : raw('fixture', 'launch', '--simulator-udid', @sim, '--scene', 'oracle').merge('firstAttempt' => a['error'], 'firstMs' => a['ms'])
    end
    @launched = true
    sleep 3
    connect_session; wait_state(@session, 120) { |x| x == 'ready' }
    probe('route', 'status: empty map', :accept, expect_session: true) { rt('status', device: false) }
    probe('route', 'status: unknown route id', :refuse, expect_session: true) { rt('status', '--route-id', 'no-such-route', device: false) }
    probe('route', 'status: map dir outside project (/etc)', :refuse, expect_session: true) { rt('status', map: '/etc', device: false) }
    loose = @map + '-mode755'; Dir.mkdir(loose, 0o755)
    probe('route', 'record: map dir mode 0755', :refuse, expect_session: true) { inputs_during { rt('record', '--route-id', 'qa-loose', '--function', 'qa-loose', '--actions', 'right', '--policy-version', POLICY, map: loose) } }
    probe('route', 'record: map dir does not exist', :refuse, expect_session: true) { rt('record', '--route-id', 'qa-x', '--function', 'qa-x', '--actions', 'right', '--policy-version', POLICY, map: @map + '-missing') }
    bad = { 'home action' => 'home', 'select under directional policy' => 'select', 'empty actions' => '', 'unknown direction' => 'right,sideways',
            '41 actions' => (['right', 'left'] * 21).first(41).join(','), 'playPause action' => 'playPause' }
    bad.each do |name, acts|
      probe('route', "record: #{name}", :refuse, expect_session: true) { inputs_during { rt('record', '--route-id', "qa-bad-#{name.hash.abs % 1000}", '--function', 'qa-bad', '--actions', acts, '--policy-version', POLICY) } }
    end
    probe('route', 'record: route id ../escape', :refuse, expect_session: true) { inputs_during { rt('record', '--route-id', '../escape', '--function', 'qa-esc', '--actions', 'right', '--policy-version', POLICY) } }
    probe('route', 'record: unknown policy', :refuse, expect_session: true) { inputs_during { rt('record', '--route-id', 'qa-pol', '--function', 'qa-pol', '--actions', 'right', '--policy-version', 'fixture-directional-v99') } }
    probe('route', 'record: settings policy on Fixture', :refuse, expect_session: true) { inputs_during { rt('record', '--route-id', 'qa-set', '--function', 'qa-set', '--actions', 'right', '--policy-version', 'settings-navigate-v1') } }
    probe('route', 'record: stale (closed) session', :refuse, expect_session: true) { rt('record', '--route-id', 'qa-stale', '--function', 'qa-stale', '--actions', 'right', '--policy-version', POLICY, session: fake) }
    qual = ->(map = @map) { routes_view(rt('status', map: map, device: false)).map { |x| [x['id'], x['qualification']] }.to_h }
    know = ->(dir) { File.join(dir, 'navigation-knowledge.json') }
    forge = ->(tag) { d = @map + "-#{tag}"; FileUtils.cp_r(@map, d); FileUtils.rm_f(File.join(d, 'route-execution.lock')); File.chmod(0o700, d); d }
    # Origin is oracle_defect_none. qa-r1 goes right; qa-r2 comes back left.
    probe('route', 'record qa-r1: right', :accept, expect_session: true) { inputs_during { rt('record', '--route-id', 'qa-r1', '--function', 'qa-right', '--actions', 'right', '--policy-version', POLICY) } }
    probe('route', 'record qa-r1 again (same id)', :refuse, expect_session: true) { inputs_during { rt('record', '--route-id', 'qa-r1', '--function', 'qa-right', '--actions', 'left', '--policy-version', POLICY) } }
    probe('route', 'record qa-r2: left (return)', :accept, expect_session: true) { inputs_during { rt('record', '--route-id', 'qa-r2', '--function', 'qa-left', '--actions', 'left', '--policy-version', POLICY) } }
    probe('route', 'traverse candidate qa-right', :refuse, expect_session: true) { inputs_during { rt('traverse', '--function', 'qa-right', '--policy-version', POLICY) } }
    probe('route', 'save recipe with candidate routes', :refuse, expect_session: true) { rt('save', '--recipe-id', 'qa-recipe', '--reviewer', 'qa666-probe-not-a-review', '--route-ids', 'qa-r1,qa-r2', '--map-revision', '1', '--policy-version', POLICY, device: false) }
    probe('route', 'replay unknown recipe', :refuse, expect_session: true) { inputs_during { rt('replay', '--recipe-id', 'qa-none') } }
    probe('route', 'batch candidate routes', :refuse, expect_session: true) { inputs_during { rt('batch', '--route-ids', 'qa-r1,qa-r2', '--map-revision', '1', '--policy-version', POLICY) } }
    probe('route', 'trial qa-r1 with wrong policy (scrolling), at origin', :refuse, expect_session: true) { inputs_during { rt('trial', '--route-id', 'qa-r1', '--policy-version', 'fixture-scrolling-v1') }.merge('qualAfter' => qual.()) }
    3.times do |i|
      probe('route', "trial #{i + 1}: qa-r1", :accept, expect_session: true) { inputs_during { rt('trial', '--route-id', 'qa-r1', '--policy-version', POLICY) } }
      probe('route', "trial #{i + 1}: qa-r2", :accept, expect_session: true) { inputs_during { rt('trial', '--route-id', 'qa-r2', '--policy-version', POLICY) } }
    end
    probe('route', 'status after 3 trials', :observe, expect_session: true) { { 'routes' => routes_view(rt('status', device: false)) } }
    probe('route', 'traverse after 3 trials, not qualified', :refuse, expect_session: true) { inputs_during { rt('traverse', '--function', 'qa-left', '--policy-version', POLICY) } }
    probe('route', 'route revision before tamper copies', :observe, expect_session: true) { { 'qual' => qual.() } }
    # Tamper and precondition tests on copies; the original map stays unchanged. Focus is at the origin.
    raise 'no recorded map; tamper tests skipped' unless File.exist?(know.(@map))
    q = forge.('forged-qualified')
    k = JSON.parse(File.read(know.(q))); k['routes'].each { |r| r['qualification'] = 'qualified' if %w[qa-r1 qa-r2].include?(r['id']) }; File.write(know.(q), JSON.generate(k))
    probe('route', 'tamper: status of hand-edited qualified', :refuse, expect_session: true) { rt('status', map: q, device: false) }
    probe('route', 'tamper: traverse hand-edited qualified', :refuse, expect_session: true) { inputs_during { rt('traverse', '--function', 'qa-right', '--policy-version', POLICY, map: q) } }
    j = forge.('broken-json'); File.write(know.(j), File.read(know.(j))[0, 300])
    probe('route', 'tamper: truncated map JSON', :refuse, expect_session: true) { rt('status', map: j, device: false) }
    w = forge.('wrong-origin')
    probe('route', 'copy: trial qa-r2 from wrong origin (0 inputs)', :observe, expect_session: true) { inputs_during { rt('trial', '--route-id', 'qa-r2', '--policy-version', POLICY, map: w) }.merge('qualAfter' => qual.(w)) }
    l = forge.('lease-lost')
    probe('route', 'copy: trial qa-r1 with closed session id (0 inputs)', :observe, expect_session: true) { inputs_during { rt('trial', '--route-id', 'qa-r1', '--policy-version', POLICY, map: l, session: fake) }.merge('qualAfter' => qual.(l)) }
    e = forge.('missing-evidence'); FileUtils.rm_rf(Dir[File.join(e, 'evidence', '*')])
    probe('route', 'copy: trial qa-r1 with evidence removed', :observe, expect_session: true) { inputs_during { rt('trial', '--route-id', 'qa-r1', '--policy-version', POLICY, map: e) }.merge('qualAfter' => qual.(e)) }
    # If that trial ran, focus is now right of the origin; send qa-r2 on the original map only in that case.
    probe('route', 'return to origin if moved (trial qa-r2)', :observe, expect_session: true) { inputs_during { rt('trial', '--route-id', 'qa-r2', '--policy-version', POLICY) } }
    a2 = forge.('forged-actions')
    k = JSON.parse(File.read(know.(a2))); k['transitions'].each { |t| t['action'] = 'down' if t['eventID'].start_with?('qa-r1.') }; File.write(know.(a2), JSON.generate(k))
    probe('route', 'tamper: trial with edited transition action (right to down)', :refuse, expect_session: true) { inputs_during { rt('trial', '--route-id', 'qa-r1', '--policy-version', POLICY, map: a2) }.merge('qualAfter' => (qual.(a2) rescue nil)) }
    probe('route', 'parallel trials on 1 map', :observe, expect_session: true) do
      a = remote_seq(@session).to_i
      t = [Thread.new { rt('trial', '--route-id', 'qa-r1', '--policy-version', POLICY) }, Thread.new { sleep 0.05; rt('trial', '--route-id', 'qa-r1', '--policy-version', POLICY) }].map(&:value)
      { 'results' => t.map { |x| [x['exit'], (x['data'] || {})['note'] || (x['error'] || {})['message']].join(': ')[0, 160] }, 'inputsSent' => remote_seq(@session).to_i - a, 'qualAfter' => qual.() }
    end
    probe('route', 'record qa-r3 (same function name as qa-r1)', :observe, expect_session: true) { inputs_during { rt('record', '--route-id', 'qa-r3', '--function', 'qa-right', '--actions', 'down', '--policy-version', POLICY) } }
    probe('route', 'qualify qa-r3 with 0 trials', :refuse, expect_session: true) { rt('qualify', '--route-id', 'qa-r3', '--reviewer', 'qa666-probe-not-a-review', '--policy-version', POLICY, device: false) }
    probe('route', 'final route states', :observe, expect_session: true) { { 'qual' => qual.() } }
    probe('route', 'trial after session disconnect', :observe) do
      s = @session; close(s)
      rt('trial', '--route-id', 'qa-r1', '--policy-version', POLICY, session: s)
    end
    probe('route', 'fixture reset', :observe) { raw('fixture', 'reset') }
  ensure
    @mcp&.close; @mcp = nil
  end

  # ---------------------------------------------------------------- SDK intents (resolve and run need a reviewed recipe)
  def intent(kind, req)
    raw('intent', kind, '--request-json', req.is_a?(String) ? req : JSON.generate(req), limit: 60)
  end

  def group_intent
    restart(FIXTURE_ARGS, WATCH)
    @map ||= File.join(@root, '.local-work/qa666-runs', "maps-intent-#{SecureRandom.hex(3)}").tap { |m| Dir.mkdir(m, 0o700) }
    connect_session; wait_state(@session, 120) { |x| x == 'ready' }
    snap_raw = raw('sdk', 'snapshot', '--endpoint', @endpoint, '--enrollment', @enroll)
    d = snap_raw['data'] || {}
    probe('intent', 'snapshot keys', :observe, expect_session: true) { { 'keys' => d.keys, 'control' => JSON.generate(d['control'])[0, 500], 'currentFocusID' => d['currentFocusID'] } }
    ctl = nil
    walk = lambda do |o|
      case o
      when Hash
        ctl ||= o if o.dig('identity', 'id') == WATCH
        o.each_value { |v| walk.(v) }
      when Array then o.each { |v| walk.(v) }
      end
    end
    walk.(d)
    ident = (ctl || {})['identity'] || {}
    base = { 'operation' => 'focus', 'simulatorID' => @sim, 'sessionID' => @session, 'mapDirectory' => @map || File.join(@root, '.local-work/qa666-runs/maps-none'),
             'recipeID' => 'northstar-watchlist-on', 'enrollmentFile' => @enroll, 'origin' => 'http://127.0.0.1:8080',
             'processID' => d['processID'] || d.dig('producer', 'processID'), 'runID' => d['runID'] || d.dig('producer', 'runID'),
             'observationRevision' => (d['control'].is_a?(Hash) ? (d['control']['revision'] || d['control']['observationRevision']) : nil) || d['observationRevision'] || d['highestSequence'],
             'control' => { 'id' => WATCH, 'lifetime' => ident['lifetime'], 'revision' => ident['revision'] }, 'postconditionStateID' => 'fixture.northstar.watchlist.on#northstar.watchlist' }
    probe('intent', 'request base (for the record)', :observe, expect_session: true) { { 'request' => base.reject { |k, _| k == 'enrollmentFile' }, 'controlFound' => !ctl.nil?, 'identity' => ident } }
    probe('intent', 'resolve: no reviewed recipe in map', :refuse, expect_session: true) { intent('resolve', base) }
    probe('intent', 'run: no reviewed recipe in map', :refuse, expect_session: true) { inputs_during { intent('run', base.merge('operation' => 'activate_once')) } }
    probe('intent', 'resolve: malformed JSON', :refuse, expect_session: true) { intent('resolve', '{"operation":') }
    probe('intent', 'resolve: control and publicLabel both', :refuse, expect_session: true) { intent('resolve', base.merge('publicLabel' => 'Watchlist')) }
    probe('intent', 'resolve: neither control nor label', :refuse, expect_session: true) { intent('resolve', base.reject { |k, _| k == 'control' }) }
    probe('intent', 'resolve: unknown operation', :refuse, expect_session: true) { intent('resolve', base.merge('operation' => 'activate_twice')) }
    probe('intent', 'resolve: maxInputs 17', :refuse, expect_session: true) { intent('resolve', base.merge('maxInputs' => 17)) }
    probe('intent', 'resolve: timeoutMS 30001', :refuse, expect_session: true) { intent('resolve', base.merge('timeoutMS' => 30_001)) }
    probe('intent', 'resolve: map outside workspace', :refuse, expect_session: true) { intent('resolve', base.merge('mapDirectory' => '/etc')) }
    probe('intent', 'resolve: origin not loopback', :refuse, expect_session: true) { intent('resolve', base.merge('origin' => 'http://192.0.2.1:8080')) }
    probe('intent', 'resolve: stale session id', :refuse, expect_session: true) { intent('resolve', base.merge('sessionID' => fake)) }
    probe('intent', 'resolve: wrong runID', :refuse, expect_session: true) { intent('resolve', base.merge('runID' => fake)) }
    probe('intent', 'resolve: unknown extra field', :refuse, expect_session: true) { intent('resolve', base.merge('qaExtra' => true)) }
    probe('intent', 'resolve: enrollment secret inline', :refuse, expect_session: true) { intent('resolve', base.merge('enrollmentSecret' => 'AAAA')) }
    probe('intent', 'resolve: 20 KB request', :refuse, expect_session: true) { intent('resolve', base.merge('publicLabel' => 'x' * 20_000).reject { |k, _| k == 'control' }) }
    probe('intent', 'inspect: missing evidence dir', :refuse, expect_session: true) { raw('intent', 'inspect', '--evidence-dir', File.join(@root, 'Diagnostics/none')) }
    probe('intent', 'mcp intent.resolve: no recipe', :observe, expect_session: true) { mcall('intent.resolve', 'request_json' => JSON.generate(base)) }
    probe('intent', 'ledger unchanged (no activation)', :observe, expect_session: true) { { 'ledger' => (ledger rescue $!.message) } }
    close(@session)
  ensure
    @mcp&.close; @mcp = nil
  end

  # ---------------------------------------------------------------- simulator diagnose (1 run, then state checks)
  def group_sdiag
    before = raw('simulator', 'readiness', '--simulator-udid', @sim)['data'] || {}
    probe('sdiag', 'catalog effect for simulator.diagnose', :observe) { (raw('capabilities', '--id', 'simulator.diagnose')['data'] || {}).then { |c| (c['entries'] || []).map { |e| e.slice('effect', 'contract') } } }
    probe('sdiag', 'diagnose: unknown UUID', :refuse) { raw('simulator', 'diagnose', '--simulator-udid', fake, limit: 120) }
    probe('sdiag', 'diagnose: run 1', :observe) do
      r = raw('simulator', 'diagnose', '--simulator-udid', @sim, timeout_ms: '30000', limit: 600)
      r.merge('foregroundAfter' => (`xcrun simctl spawn #{@sim} launchctl list 2>/dev/null | grep -c UIKitApplication`.strip rescue nil))
    end
    probe('sdiag', 'diagnose: run 2 at once with MCP', :observe) do
      t = Thread.new { raw('simulator', 'diagnose', '--simulator-udid', @sim, limit: 600) }
      sleep 1
      m = mcall('simulator.diagnose', { 'simulator_udid' => @sim }, timeout: 600)
      { 'cli' => t.value.slice('exit', 'success', 'error', 'ms'), 'mcp' => m.slice('success', 'error', 'ms') }
    end
    probe('sdiag', 'readiness after diagnose', :observe) do
      a = raw('simulator', 'readiness', '--simulator-udid', @sim)['data'] || {}
      { 'before' => before['can_run'], 'after' => a['can_run'], 'notReady' => (a['checks'] || []).reject { |c| c['state'] == 'ready' }.map { |c| c.slice('code', 'state') } }
    end
  ensure
    @mcp&.close; @mcp = nil
  end

  # ---------------------------------------------------------------- Settings map (Simulator only, navigation only)
  def sm_id(r)
    d = r['data']; d.is_a?(Hash) ? (d['rawValue'] || d.dig('runID', 'rawValue')) : nil
  end

  def sm_status(id)
    d = raw('settings-map', 'status', id)['data'] || {}
    d.slice('phase', 'stopReason', 'completedTransitionCount', 'blockedRowCount', 'progress', 'currentScreen').compact
  end

  def sm_wait(id, seconds)
    t0 = Process.clock_gettime(Process::CLOCK_MONOTONIC); s = nil
    loop do
      s = sm_status(id)
      break unless %w[running starting pending queued preparing].include?(s['phase'])
      break if Process.clock_gettime(Process::CLOCK_MONOTONIC) - t0 > seconds
      sleep 3
    end
    s.merge('waitedS' => (Process.clock_gettime(Process::CLOCK_MONOTONIC) - t0).round(1))
  end

  def sm_start(*extra, policy: 'settings-map-v1')
    raw('settings-map', 'start', '--policy-version', policy, '--simulator-udid', @sim, *extra)
  end

  def group_smap
    probe('smap', 'checkpoints before', :accept) { raw('settings-map', 'checkpoints', '--simulator-udid', @sim) }
    probe('smap', 'start: unknown policy', :refuse) { sm_start(policy: 'settings-map-v99') }
    probe('smap', 'start: fixture policy', :refuse) { sm_start(policy: 'fixture-directional-v1') }
    probe('smap', 'start: max-inputs 0', :refuse) { sm_start('--max-inputs', '0') }
    probe('smap', 'start: max-inputs 2001', :refuse) { sm_start('--max-inputs', '2001') }
    probe('smap', 'start: unknown Simulator UUID', :refuse) { raw('settings-map', 'start', '--policy-version', 'settings-map-v1', '--simulator-udid', fake) }
    probe('smap', 'start: udid booted', :refuse) { raw('settings-map', 'start', '--policy-version', 'settings-map-v1', '--simulator-udid', 'booted') }
    probe('smap', 'mcp start: device_id and simulator_udid both', :observe) { mcall('settings_map.start', 'policy_version' => 'settings-map-v1', 'simulator_udid' => @sim, 'device_id' => 'qa666-not-a-device') }
    probe('smap', 'status: unknown run', :refuse) { raw('settings-map', 'status', fake) }
    probe('smap', 'cancel: unknown run', :refuse) { raw('settings-map', 'cancel', fake) }
    probe('smap', 'export: unknown run', :refuse) { raw('settings-map', 'export', fake) }
    # Main run: 20 inputs, DFS.
    main = nil
    probe('smap', 'run: 20 inputs dfs', :observe) do
      r = sm_start('--max-inputs', '20', '--strategy', 'dfs'); main = sm_id(r)
      r.slice('exit', 'success', 'error', 'ms').merge('id' => main, 'end' => main && sm_wait(main, 660))
    end
    probe('smap', 'run 2 while run 1 just started', :observe) do
      a = sm_start('--max-inputs', '10'); ia = sm_id(a); sleep 0.5
      b = sm_start('--max-inputs', '10'); ib = sm_id(b)
      { 'first' => ia, 'second' => ib || b['error'], 'secondSuccess' => b['success'], 'endA' => ia && sm_wait(ia, 300), 'endB' => ib && sm_wait(ib, 300) }
    end
    probe('smap', 'remote session open, then start', :observe) do
      connect_session; wait_state(@session, 120) { |x| x == 'ready' }
      r = sm_start('--max-inputs', '5'); i = sm_id(r)
      res = { 'start' => i || r['error'], 'end' => i && sm_wait(i, 300), 'sessionAfter' => state_of(@session) }
      close(@session); res
    end
    probe('smap', 'cancel after 4 s of a 50-input run', :observe) do
      r = sm_start('--max-inputs', '50'); i = sm_id(r); sleep 4
      c = raw('settings-map', 'cancel', i); a = Time.now
      e = sm_wait(i, 300)
      { 'id' => i, 'cancel' => c.slice('success', 'error'), 'toTerminalS' => (Time.now - a).round(1), 'end' => e, 'cancelAgain' => raw('settings-map', 'cancel', i).slice('success', 'error') }
    end
    probe('smap', 'checkpoints after runs', :observe) { (raw('settings-map', 'checkpoints', '--simulator-udid', @sim)['data'] || []).then { |c| c.is_a?(Array) ? c.first(5).map { |x| JSON.generate(x)[0, 300] } : c } }
    cp = (raw('settings-map', 'checkpoints', '--simulator-udid', @sim)['data'] || [])
    op = cp.is_a?(Array) && cp.first ? (cp.first['operationID'] || cp.first['operation_id'] || cp.first.dig('runID', 'rawValue') || cp.first['id']) : main
    probe('smap', 'resume: wrong policy', :refuse) { raw('settings-map', 'resume', op.to_s, '--policy-version', 'settings-map-disclosure-v1', '--simulator-udid', @sim) }
    probe('smap', 'resume: unknown operation', :refuse) { raw('settings-map', 'resume', fake, '--policy-version', 'settings-map-v1', '--simulator-udid', @sim) }
    probe('smap', 'resume: checkpoint, 10 inputs', :observe) do
      r = raw('settings-map', 'resume', op.to_s, '--policy-version', 'settings-map-v1', '--simulator-udid', @sim, '--max-inputs', '10'); i = sm_id(r)
      { 'op' => op, 'resume' => i || r['error'], 'end' => i && sm_wait(i, 300) }
    end
    if main
      %w[json markdown html].each do |fmt|
        probe('smap', "export #{fmt}", :observe) do
          r = fmt == 'json' ? raw('settings-map', 'export', main) : raw('settings-map', 'export', main, "--#{fmt}")
          r.slice('exit', 'success', 'error', 'stdoutBytes', 'ms')
        end
      end
      probe('smap', 'export json: blocked rows and transitions', :observe) do
        d = raw('settings-map', 'export', main)['data'] || {}
        s = JSON.generate(d)
        { 'keys' => d.keys, 'bytes' => s.bytesize, 'unsafeWords' => s.scan(/(?i)\b(erase|reset|delete|purchase|buy|sign out|restart|remove)\b/).flatten.tally,
          'homePaths' => s.scan(%r{/Users/[^/"]+}).uniq.size, 'uuids' => s.scan(/\h{8}-\h{4}-\h{4}-\h{4}-\h{12}/).uniq.size }
      end
    end
    probe('smap', 'readiness after Settings runs', :observe) do
      a = raw('simulator', 'readiness', '--simulator-udid', @sim)['data'] || {}
      { 'canRun' => a['can_run'], 'notReady' => (a['checks'] || []).reject { |c| c['state'] == 'ready' }.map { |c| c['code'] },
        'foreground' => `xcrun simctl spawn #{@sim} launchctl list 2>/dev/null`.scan(/UIKitApplication:([\w.]+)/).flatten.uniq }
    end
  ensure
    @mcp&.close; @mcp = nil
  end

  # ---------------------------------------------------------------- reviewed routes (Joe 2026-11-27: "Yes do both")
  # Scope: throwaway QA routes on the Fixture oracle scene in a new QA map. Reviewer authority: Joe's chat message.
  REVIEWER = 'joe-chat-20261127-do-both'

  def map_rev(map = @map)
    (rt('status', map: map, device: false)['data'] || {})['mapRevision'].to_s
  end

  def group_reviewed
    @map = File.join(@root, '.local-work/qa666-runs', "maps-reviewed-#{SecureRandom.hex(3)}"); Dir.mkdir(@map, 0o700)
    probe('reviewed', 'fixture launch --scene oracle (1 retry)', :accept) do
      a = raw('fixture', 'launch', '--simulator-udid', @sim, '--scene', 'oracle')
      a['success'] ? a : raw('fixture', 'launch', '--simulator-udid', @sim, '--scene', 'oracle').merge('firstAttempt' => a['error'])
    end
    @launched = true; sleep 3
    connect_session; wait_state(@session, 120) { |x| x == 'ready' }
    probe('reviewed', 'record qa-r1 right', :accept, expect_session: true) { inputs_during { rt('record', '--route-id', 'qa-r1', '--function', 'qa-right', '--actions', 'right', '--policy-version', POLICY) } }
    probe('reviewed', 'record qa-r2 left', :accept, expect_session: true) { inputs_during { rt('record', '--route-id', 'qa-r2', '--function', 'qa-left', '--actions', 'left', '--policy-version', POLICY) } }
    3.times do |i|
      %w[qa-r1 qa-r2].each { |id| probe('reviewed', "trial #{i + 1} #{id}", :accept, expect_session: true) { inputs_during { rt('trial', '--route-id', id, '--policy-version', POLICY) } } }
    end
    probe('reviewed', 'qualify: unknown reviewer format (empty)', :refuse, expect_session: true) { rt('qualify', '--route-id', 'qa-r1', '--reviewer', '', '--policy-version', POLICY, device: false) }
    probe('reviewed', 'qualify: wrong policy', :refuse, expect_session: true) { rt('qualify', '--route-id', 'qa-r1', '--reviewer', REVIEWER, '--policy-version', 'fixture-scrolling-v1', device: false) }
    %w[qa-r1 qa-r2].each { |id| probe('reviewed', "qualify #{id}", :accept, expect_session: true) { rt('qualify', '--route-id', id, '--reviewer', REVIEWER, '--policy-version', POLICY, device: false) } }
    probe('reviewed', 'qualify qa-r1 again', :observe, expect_session: true) { rt('qualify', '--route-id', 'qa-r1', '--reviewer', REVIEWER, '--policy-version', POLICY, device: false) }
    probe('reviewed', 'status', :observe, expect_session: true) { { 'routes' => routes_view(rt('status', device: false)), 'rev' => map_rev } }
    probe('reviewed', 'traverse qa-right', :accept, expect_session: true) { inputs_during { rt('traverse', '--function', 'qa-right', '--policy-version', POLICY) } }
    probe('reviewed', 'traverse qa-right again (wrong origin now)', :refuse, expect_session: true) { inputs_during { rt('traverse', '--function', 'qa-right', '--policy-version', POLICY) }.merge('qualAfter' => routes_view(rt('status', device: false)).map { |x| [x['id'], x['qualification']] }.to_h) }
    probe('reviewed', 'traverse qa-left (compact)', :accept, expect_session: true) { inputs_during { rt('traverse', '--function', 'qa-left', '--policy-version', POLICY, '--compact', 'true') } }
    probe('reviewed', 'batch: stale map revision', :refuse, expect_session: true) { inputs_during { rt('batch', '--route-ids', 'qa-r1,qa-r2', '--map-revision', '1', '--policy-version', POLICY) } }
    probe('reviewed', 'batch: same route twice', :refuse, expect_session: true) { inputs_during { rt('batch', '--route-ids', 'qa-r1,qa-r1', '--map-revision', map_rev, '--policy-version', POLICY) } }
    probe('reviewed', 'batch qa-r1,qa-r2', :accept, expect_session: true) { inputs_during { rt('batch', '--route-ids', 'qa-r1,qa-r2', '--map-revision', map_rev, '--policy-version', POLICY) } }
    probe('reviewed', 'save: wrong reviewer empty', :refuse, expect_session: true) { rt('save', '--recipe-id', 'qa-recipe', '--reviewer', '', '--route-ids', 'qa-r1,qa-r2', '--map-revision', map_rev, '--policy-version', POLICY, device: false) }
    probe('reviewed', 'save: pacing minimum-interval 2001', :refuse, expect_session: true) { rt('save', '--recipe-id', 'qa-recipe', '--reviewer', REVIEWER, '--route-ids', 'qa-r1,qa-r2', '--map-revision', map_rev, '--policy-version', POLICY, '--minimum-interval-ms', '2001', device: false) }
    probe('reviewed', 'save qa-recipe', :accept, expect_session: true) { rt('save', '--recipe-id', 'qa-recipe', '--reviewer', REVIEWER, '--route-ids', 'qa-r1,qa-r2', '--map-revision', map_rev, '--policy-version', POLICY, device: false) }
    probe('reviewed', 'save qa-recipe again (same id)', :refuse, expect_session: true) { rt('save', '--recipe-id', 'qa-recipe', '--reviewer', REVIEWER, '--route-ids', 'qa-r1,qa-r2', '--map-revision', map_rev, '--policy-version', POLICY, device: false) }
    probe('reviewed', 'review qa-recipe', :accept, expect_session: true) { rt('review', '--recipe-id', 'qa-recipe', device: false) }
    probe('reviewed', 'replay qa-recipe', :accept, expect_session: true) { inputs_during { rt('replay', '--recipe-id', 'qa-recipe') } }
    probe('reviewed', 'mcp replay qa-recipe', :observe, expect_session: true) { inputs_during { mcall('navigation.route_replay', { 'recipe_id' => 'qa-recipe', 'map_dir' => @map, 'simulator_udid' => @sim, 'session' => @session }, timeout: 90) } }
    probe('reviewed', 'map files', :observe, expect_session: true) { { 'files' => Dir.children(@map).sort } }
    know = ->(dir) { File.join(dir, 'navigation-knowledge.json') }
    forge = ->(tag) { d = @map + "-#{tag}"; FileUtils.cp_r(@map, d); FileUtils.rm_f(File.join(d, 'route-execution.lock')); File.chmod(0o700, d); d }
    # Recipe file tamper: change any 'right' to 'down' in files whose name has 'recipe'.
    rc = forge.('forged-recipe')
    files = Dir.glob(File.join(rc, '**', '*recipe*')).select { |f| File.file?(f) }
    files.each { |f| File.write(f, File.read(f).gsub('"right"', '"down"')) }
    probe('reviewed', 'tamper: replay with edited recipe file', :refuse, expect_session: true) { inputs_during { rt('replay', '--recipe-id', 'qa-recipe', map: rc) }.merge('editedFiles' => files.map { |f| f.sub(rc, '') }) }
    w = forge.('wrong-origin')
    probe('reviewed', 'copy: traverse qa-left from wrong origin (0 inputs)', :observe, expect_session: true) { inputs_during { rt('traverse', '--function', 'qa-left', '--policy-version', POLICY, map: w) }.merge('qualAfter' => routes_view(rt('status', map: w, device: false)).map { |x| [x['id'], x['qualification']] }.to_h) }
    probe('reviewed', 'copy: replay after invalidation', :refuse, expect_session: true) { inputs_during { rt('replay', '--recipe-id', 'qa-recipe', map: w) } }
    # R3 on qualified routes: edit the action of qualified qa-r1 from right to down.
    a2 = forge.('forged-action')
    k = JSON.parse(File.read(know.(a2))); k['transitions'].each { |t| t['action'] = 'down' if t['eventID'].start_with?('qa-r1.') }; File.write(know.(a2), JSON.generate(k))
    probe('reviewed', 'tamper: status of qualified route with edited action', :observe, expect_session: true) { { 'routes' => routes_view(rt('status', map: a2, device: false)), 'error' => rt('status', map: a2, device: false)['error'] } }
    probe('reviewed', 'tamper: traverse qualified route with edited action', :refuse, expect_session: true) { inputs_during { rt('traverse', '--function', 'qa-right', '--policy-version', POLICY, map: a2) } }
    probe('reviewed', 'tamper: replay recipe with edited action', :refuse, expect_session: true) { inputs_during { rt('replay', '--recipe-id', 'qa-recipe', map: a2) } }
    probe('reviewed', 'final original state', :observe, expect_session: true) { { 'routes' => routes_view(rt('status', device: false)) } }
    close(@session)
    probe('reviewed', 'fixture reset', :observe) { raw('fixture', 'reset') }
  ensure
    @mcp&.close; @mcp = nil
  end

  # ================================================================ variety round (Joe, 2026-11-27: "Keep testing ad more variety")
  # MCP fuzz: every tool that has required fields gets {} and then wrong types. TTR must refuse before any effect.
  def group_fuzz
    tools = mcp.tools
    probe('fuzz', 'tool count', :observe) { { 'tools' => tools.size } }
    rows = []
    tools.each do |t|
      req = t.dig('inputSchema', 'required') || []
      next if req.empty?
      props = t.dig('inputSchema', 'properties') || {}
      empty = mcall(t['name'], {}, timeout: 30)
      wrong = req.to_h { |k| [k, (props.dig(k, 'type') == 'string' ? 12_345 : 'qa666-wrong-type')] }
      typed = mcall(t['name'], wrong, timeout: 30)
      long = req.to_h { |k| [k, props.dig(k, 'type') == 'string' ? 'x' * 70_000 : 1] }
      big = mcall(t['name'], long, timeout: 30)
      rows << { 'tool' => t['name'], 'empty' => empty['success'], 'emptyMs' => empty['ms'], 'emptyMsg' => empty['error'].to_s[0, 80],
                'wrongType' => typed['success'], 'wrongMsg' => typed['error'].to_s[0, 80], 'long' => big['success'], 'longMsg' => big['error'].to_s[0, 80] }
    end
    File.write(@out + '/fuzz-rows.json', JSON.pretty_generate(rows))
    probe('fuzz', 'required-field fuzz summary', :observe) do
      { 'toolsWithRequired' => rows.size, 'acceptedEmpty' => rows.select { |r| r['empty'] }.map { |r| r['tool'] },
        'acceptedWrongType' => rows.select { |r| r['wrongType'] }.map { |r| r['tool'] }, 'acceptedLong' => rows.select { |r| r['long'] }.map { |r| r['tool'] },
        'timeouts' => rows.select { |r| [r['emptyMsg'], r['wrongMsg'], r['longMsg']].any? { |m| m =~ /timeout|closed/i } }.map { |r| r['tool'] },
        'genericMessages' => rows.count { |r| r['emptyMsg'] =~ /TVTestRig operation failed/ } }
    end
    probe('fuzz', 'unknown tool name', :observe) { mcall('qa666.not_a_tool') }
    probe('fuzz', 'raw JSON-RPC: unknown method', :observe) { mcp.request('qa666/unknown').slice('error') }
    probe('fuzz', 'raw JSON-RPC: tools/call without name', :observe) { mcp.request('tools/call', {}).slice('error', 'result') }
  ensure
    @mcp&.close; @mcp = nil
  end

  # Each public Fixture scene and scenario: launch, service ready, launch again (F1), time.
  def group_scenes
    sc = raw('fixture', 'scenarios')
    ids = ((sc['data'] || {})['scenarios'] || []).map { |s| s['id'] }
    probe('scenes', 'scenarios', :accept) { sc.merge('ids' => ids) }
    probe('scenes', 'scenarios --id unknown', :refuse) { raw('fixture', 'scenarios', '--id', 'qa666-none') }
    probe('scenes', 'launch: both --scenario and --scene', :refuse) { raw('fixture', 'launch', '--simulator-udid', @sim, '--scenario', ids.first.to_s, '--scene', 'oracle') }
    probe('scenes', 'launch: unknown scene', :refuse) { raw('fixture', 'launch', '--simulator-udid', @sim, '--scene', 'qa666') }
    probe('scenes', 'launch: unknown scenario', :refuse) { raw('fixture', 'launch', '--simulator-udid', @sim, '--scenario', 'qa666') }
    probe('scenes', 'terminate, then terminate again', :observe) { [raw('fixture', 'terminate', '--simulator-udid', @sim), raw('fixture', 'terminate', '--simulator-udid', @sim)].map { |x| x.slice('success', 'exit', 'error', 'ms') } }
    targets = ids.map { |i| ['--scenario', i] } + [%w[--scene oracle], %w[--scene library]]
    targets.each do |flag, id|
      probe('scenes', "launch #{id} from stopped", :accept) { raw('fixture', 'terminate', '--simulator-udid', @sim); raw('fixture', 'launch', '--simulator-udid', @sim, flag, id) }
      probe('scenes', "launch #{id} while running (F1)", :observe) { raw('fixture', 'launch', '--simulator-udid', @sim, flag, id).slice('success', 'exit', 'error', 'ms') }
      probe('scenes', "activate #{id}", :observe) { raw('fixture', 'activate', '--simulator-udid', @sim).slice('success', 'exit', 'error', 'ms') }
    end
    probe('scenes', 'fixture env', :observe) { raw('fixture', 'env') }
    probe('scenes', 'fixture env: non-loopback URL', :refuse) { raw('fixture', 'env', '--fixture-url', 'http://192.0.2.1:8080') }
    probe('scenes', 'fixture reset: file URL', :refuse) { raw('fixture', 'reset', '--fixture-url', 'file:///etc/passwd') }
    probe('scenes', 'fixture reset: port 1', :refuse) { raw('fixture', 'reset', '--fixture-url', 'http://127.0.0.1:1') }
    probe('scenes', 'final terminate', :observe) { raw('fixture', 'terminate', '--simulator-udid', @sim).slice('success', 'error') }
  end

  # The --project argument: missing, relative, a file, system folders, a symlink, a very long path.
  def group_workspace
    f = File.join(@out, 'not-a-folder.txt'); File.write(f, 'x')
    link = File.join(@out, 'project-link'); File.symlink(@root, link) rescue nil
    { 'missing folder' => File.join(@root, '.local-work/qa666-none'), 'relative .' => '.', 'a file' => f, '/etc' => '/etc', '/' => '/',
      'symlink to project' => link, '4,000-byte path' => '/' + ('a' * 3999), 'NUL byte' => "#{@root}\u0000x", 'parent of project' => File.dirname(@root),
      'subfolder of project' => File.join(@root, 'Docs') }.each do |name, path|
      probe('workspace', "--project #{name}: status", name.start_with?('symlink', 'subfolder') ? :observe : :refuse) { raw('status', project: path) }
    end
    probe('workspace', 'no --project: status', :observe) { raw('status', project: nil) }
    probe('workspace', 'no --project: readiness', :observe) { raw('simulator', 'readiness', '--simulator-udid', @sim, project: nil).slice('success', 'exit', 'error') }
  end

  # A 2nd accessibility profile (bold text) and bad profile definitions.
  def group_profile2
    connect_session; s = @session; wait_state(s, 120) { |x| x == 'ready' }
    bad = { 'unknown setting' => { 'id' => 'qa-x', 'settings' => [{ 'setting' => 'qa666_setting', 'value' => 'on' }] },
            'bad value' => { 'id' => 'qa-x', 'settings' => [{ 'setting' => 'bold_text', 'value' => 'maybe' }] },
            'same setting twice' => { 'id' => 'qa-x', 'settings' => [{ 'setting' => 'bold_text', 'value' => 'on' }, { 'setting' => 'bold_text', 'value' => 'off' }] },
            'empty settings' => { 'id' => 'qa-x', 'settings' => [] }, 'empty id' => { 'id' => '', 'settings' => [{ 'setting' => 'bold_text', 'value' => 'on' }] },
            'id 200 chars' => { 'id' => 'a' * 200, 'settings' => [{ 'setting' => 'bold_text', 'value' => 'on' }] } }
    bad.each { |name, pj| probe('profile2', "inspect: #{name}", :observe, expect_session: true) { rec_view(prof('inspect', s, 'profile_json' => JSON.generate(pj))) } }
    op = nil
    probe('profile2', 'bold: inspect', :observe, expect_session: true) { v = rec_view(prof('inspect', s, 'profile_json' => JSON.generate(AccessibilityProfileBold))); op = v['id']; v.merge('settled' => op && settle(op, %w[inspecting], 200)) }
    if op && op_record(op)['phase'] == 'prepared'
      probe('profile2', 'bold: apply', :observe, expect_session: true) { rec_view(prof('apply', s, 'operation' => op)).merge('settled' => settle(op, %w[prepared applying], 200)) }
      probe('profile2', 'bold: apply again while active', :observe, expect_session: true) { rec_view(prof('apply', s, 'operation' => op)) }
      probe('profile2', 'bold: hcf inspect while bold active', :observe, expect_session: true) { rec_view(prof('inspect', s, 'profile_json' => JSON.generate(AccessibilityProfileHCF))) }
      probe('profile2', 'bold: restore', :observe, expect_session: true) { rec_view(prof('restore', s, 'operation' => op)).merge('settled' => settle(op, %w[active restoring], 200)) }
      probe('profile2', 'bold: restore again', :observe, expect_session: true) { rec_view(prof('restore', s, 'operation' => op)) }
      probe('profile2', 'bold: verify original', :observe, expect_session: true) do
        v = rec_view(prof('inspect', s, 'profile_json' => JSON.generate(AccessibilityProfileBold))); o = v['id']
        { 'before' => op_record(op)['entries'], 'now' => o && settle(o, %w[inspecting], 200)['entries'] }
      end
    end
    close(s)
  ensure
    @mcp&.close; @mcp = nil
  end

  # Other Settings map policies with 5 inputs each.
  def group_smap2
    %w[settings-map-v2 settings-map-disclosure-v1 settings-focus-survey-v1 settings-map-rules-v1].each do |pol|
      probe('smap2', "#{pol}: 5 inputs", :observe) do
        r = sm_start('--max-inputs', '5', policy: pol); i = sm_id(r)
        e = i && sm_wait(i, 300)
        x = i ? (raw('settings-map', 'export', i)['data'] || {}) : {}
        { 'start' => i || r['error'], 'end' => e, 'reasons' => ((x['summary'] || {})['blockedRows'] || []).map { |b| b['reason'] }.tally, 'exportBytes' => JSON.generate(x).bytesize }
      end
    end
  end

  # Chaos on the qualified QA recipe from harden-33: Fixture killed during replay; CLI and MCP at once; forged trials.
  def group_chaos
    @map = Dir[File.join(@root, '.local-work/qa666-runs/maps-reviewed-*')].reject { |d| d =~ /-(forged|wrong)/ }.max_by { |d| File.mtime(d) }
    raise 'no reviewed QA map' unless @map
    probe('chaos', 'reviewed map', :observe) { { 'map' => File.basename(@map), 'routes' => routes_view(rt('status', device: false)) } }
    probe('chaos', 'fixture launch oracle', :accept) { a = raw('fixture', 'launch', '--simulator-udid', @sim, '--scene', 'oracle'); a['success'] ? a : raw('fixture', 'launch', '--simulator-udid', @sim, '--scene', 'oracle') }
    @launched = true; sleep 3
    connect_session; wait_state(@session, 120) { |x| x == 'ready' }
    probe('chaos', 'replay, Fixture terminated after 2 s', :observe, expect_session: true) do
      t = Thread.new { rt('replay', '--recipe-id', 'qa-recipe') }
      sleep 2; system('xcrun', 'simctl', 'terminate', @sim, @bundle)
      r = t.value; d = r['data'] || {}
      { 'exit' => r['exit'], 'note' => d['note'], 'stop' => (d['batchOutcome'] || d['outcome'] || {})['stopReason'], 'unexecuted' => (d['batchOutcome'] || {})['unexecutedRouteIDs'],
        'error' => r['error'], 'qualAfter' => routes_view(rt('status', device: false)).map { |x| [x['id'], x['qualification']] }.to_h, 'sessionState' => state_of(@session) }
    end
    probe('chaos', 'readiness after Fixture kill', :observe, expect_session: true) { r = raw('simulator', 'readiness', '--simulator-udid', @sim)['data'] || {}; { 'canRun' => r['can_run'], 'notReady' => (r['checks'] || []).reject { |c| c['state'] == 'ready' }.map { |c| c['code'] } } }
    probe('chaos', 'replay again after Fixture kill (no Fixture)', :observe, expect_session: true) { inputs_during { rt('replay', '--recipe-id', 'qa-recipe') } }
    close(@session) rescue nil
    # Forged trials: record a new route, write 3 invented successful trials into the map file, then qualify.
    probe('chaos', 'relaunch oracle', :accept) { raw('fixture', 'launch', '--simulator-udid', @sim, '--scene', 'oracle') }
    sleep 3
    connect_session; wait_state(@session, 120) { |x| x == 'ready' }
    @map = File.join(@root, '.local-work/qa666-runs', "maps-forged-trials-#{SecureRandom.hex(3)}"); Dir.mkdir(@map, 0o700)
    probe('chaos', 'record qa-f1 right', :accept, expect_session: true) { inputs_during { rt('record', '--route-id', 'qa-f1', '--function', 'qa-forged', '--actions', 'right', '--policy-version', POLICY) } }
    kf = File.join(@map, 'navigation-knowledge.json'); k = JSON.parse(File.read(kf))
    ctx = k['routes'].first['context']
    k['trials'] = (k['trials'] || []) + 3.times.map { |i| { 'id' => "qa-forged-trial-#{i + 1}", 'routeID' => 'qa-f1', 'context' => ctx, 'evidenceIDs' => [SecureRandom.hex(32)], 'evidenceVerified' => true, 'succeeded' => true } }
    k['revision'] = k['revision'].to_i + 1
    File.write(kf, JSON.generate(k))
    probe('chaos', 'status after forged trials', :observe, expect_session: true) { r = rt('status', device: false); { 'routes' => routes_view(r), 'error' => r['error'] } }
    probe('chaos', 'qualify route with forged trials', :refuse, expect_session: true) { rt('qualify', '--route-id', 'qa-f1', '--reviewer', 'qa666-forged-trials-test', '--policy-version', POLICY, device: false) }
    probe('chaos', 'traverse forged-qualified route (back at origin first)', :refuse, expect_session: true) do
      press_raw(@session, 'left'); sleep 1
      inputs_during { rt('traverse', '--function', 'qa-forged', '--policy-version', POLICY) }
    end
    # CLI traverse and MCP replay on 1 session at the same time (original reviewed map).
    @map = Dir[File.join(@root, '.local-work/qa666-runs/maps-reviewed-*')].reject { |d| d =~ /-(forged|wrong)/ }.max_by { |d| File.mtime(d) }
    probe('chaos', 'CLI traverse and MCP replay at once', :observe, expect_session: true) do
      st = routes_view(rt('status', device: false))
      a = remote_seq(@session).to_i
      t = Thread.new { rt('traverse', '--function', 'qa-right', '--policy-version', POLICY) }
      m = mcall('navigation.route_replay', { 'recipe_id' => 'qa-recipe', 'map_dir' => @map, 'simulator_udid' => @sim, 'session' => @session }, timeout: 90)
      c = t.value
      { 'routesBefore' => st.map { |x| [x['id'], x['qualification']] }, 'cli' => [c['exit'], (c['data'] || {})['note'] || (c['error'] || {})['message']], 'mcp' => [m['success'], m['error'].to_s[0, 160]], 'inputsSent' => remote_seq(@session).to_i - a }
    end
    close(@session)
    probe('chaos', 'fixture reset', :observe) { raw('fixture', 'reset') }
  ensure
    @mcp&.close; @mcp = nil
  end

  # Northstar intent: qualify the Watchlist recipe (TTR's own helper), then run, refuse and race intents.
  include WatchlistRecipe

  def group_intent2
    dir = File.join(@root, '.local-work/qa666-runs', "watchlist-#{SecureRandom.hex(3)}")
    target = nil
    restart(FIXTURE_ARGS, WATCH)
    connect_session; wait_state(@session, 120) { |x| x == 'ready' }
    probe('intent2', 'qualify Watchlist recipe (3 off-to-on trials)', :observe, expect_session: true) { target = qualify_watchlist(dir); { 'target' => target, 'routes' => routes_view(rt('status', map: dir, device: false)) } }
    raise 'qualification failed' unless target
    restart(FIXTURE_ARGS, WATCH); press('right'); focused = snap
    bound = dir + '-bound'
    probe('intent2', 'save SDK-bound recipe', :observe, expect_session: true) { bind_watchlist(bound, dir, target, focused) }
    req = ->(f, extra = {}) { { operation: 'activate_once', simulatorID: @sim, sessionID: @session, mapDirectory: bound, recipeID: WATCHLIST_RECIPE, enrollmentFile: @enroll,
                                 origin: 'http://127.0.0.1:8080', processID: f.fetch('processID'), runID: @run, observationRevision: f.fetch('control').fetch('revision'),
                                 control: control_row(f).fetch('identity'), postconditionStateID: checkpoint(true), maxInputs: 1, timeoutMS: 30_000 }.merge(extra) }
    probe('intent2', 'observation revision drift while idle', :observe, expect_session: true) do
      r0 = focused.dig('control', 'revision'); sleep 5; f1 = snap
      { 'before' => r0, 'after5s' => f1.dig('control', 'revision'), 'scope' => f1.dig('control', 'scope') }
    end
    probe('intent2', 'resolve (no input, fresh observation)', :accept, expect_session: true) { inputs_during { intent('resolve', req.(snap)) } }
    probe('intent2', 'run: focus operation with activate postcondition', :refuse, expect_session: true) { inputs_during { intent('run', req.(focused, operation: 'focus')) } }
    probe('intent2', 'run: maxInputs 0', :refuse, expect_session: true) { inputs_during { intent('run', req.(focused, maxInputs: 0)) } }
    probe('intent2', 'run: wrong postcondition (off)', :refuse, expect_session: true) { inputs_during { intent('run', req.(focused, postconditionStateID: checkpoint(false))) } }
    probe('intent2', 'run: stale observationRevision', :refuse, expect_session: true) { inputs_during { intent('run', req.(focused, observationRevision: focused.dig('control', 'revision').to_i + 7)) } }
    probe('intent2', 'run: activate_once (positive)', :observe, expect_session: true) do
      r = inputs_during { intent('run', req.(snap)) }
      r.merge('ledger' => ledger['activations'].map { |a| a['handler'] }, 'state' => (r['data'] || {})['state'])
    end
    probe('intent2', 'run again: already on', :observe, expect_session: true) { r = inputs_during { intent('run', req.(snap)) }; r.merge('ledgerSize' => ledger['activations'].size, 'state' => (r['data'] || {})['state']) }
    probe('intent2', 'inspect positive evidence', :observe, expect_session: true) do
      e = Dir[File.join(@root, 'Diagnostics/Runtime/Intents/*')].max_by { |d| File.mtime(d) }
      raw('intent', 'inspect', '--evidence-dir', e)
    end
    probe('intent2', 'inspect after evidence file edit', :refuse, expect_session: true) do
      e = Dir[File.join(@root, 'Diagnostics/Runtime/Intents/*')].max_by { |d| File.mtime(d) }
      c = e + '-qa-tamper'; FileUtils.cp_r(e, c)
      j = Dir[File.join(c, '**', '*.json')].first; File.write(j, File.read(j).sub('verified', 'verifieX')) if j
      raw('intent', 'inspect', '--evidence-dir', c).merge('edited' => j && j.sub(c, ''))
    end
    # Stale lifetime: a new Fixture launch gives a new run; the old request must refuse.
    old = focused
    restart(FIXTURE_ARGS, WATCH); press('right')
    probe('intent2', 'run: request from previous Fixture run', :refuse, expect_session: true) { inputs_during { intent('run', req.(old)) }.merge('ledger' => ledger['activations'].size) }
    probe('intent2', 'run: 2 intents at once', :observe, expect_session: true) do
      f = snap; bound2 = dir + '-bound2'; bind_watchlist(bound2, dir, target, f); f = snap; a = remote_seq(@session).to_i
      rs = [Thread.new { intent('run', req.(f, mapDirectory: bound2)) }, Thread.new { sleep 0.05; intent('run', req.(f, mapDirectory: bound2)) }].map(&:value)
      { 'states' => rs.map { |r| (r['data'] || {})['state'] || (r['error'] || {})['message'].to_s[0, 100] }, 'inputsSent' => remote_seq(@session).to_i - a, 'ledger' => ledger['activations'].size }
    end
    close(@session)
  ensure
    @mcp&.close; @mcp = nil
  end

  def run(groups)
    save(@out + '/meta.json', { 'schema' => 1, 'executor' => 'Maximum-mini-NUIAK QA666 harden', 'groups' => groups,
                                'ttrRevision' => `git -C #{@root} rev-parse HEAD`.strip, 'cliDigest' => Digest::SHA256.file(@cli).hexdigest,
                                'startedAt' => Time.now.utc.iso8601, 'appPid' => @app_pid, 'startHealth' => health })
    groups.each do |g|
      begin
        send("group_#{g}")
      rescue => e
        probe(g, "group aborted: #{e.class}", :observe) { { 'exception' => e.message, 'backtrace' => e.backtrace.first(5) } }
      ensure
        close(@session) if @session
      end
    end
  ensure
    system('xcrun', 'simctl', 'terminate', @sim, @bundle) if @launched
    FileUtils.rm_f(Dir[@out + '/enroll-*.json'])
    summary = @rows.group_by { |r| r['verdict'] }.transform_values(&:size)
    save(@out + '/summary.json', { 'finishedAt' => Time.now.utc.iso8601, 'verdicts' => summary, 'endHealth' => health,
                                   'failures' => @rows.reject { |r| %w[pass observed].include?(r['verdict']) }.map { |r| r.slice('group', 'probe', 'verdict', 'result') } })
    puts JSON.generate(summary)
  end
end

if __FILE__ == $PROGRAM_NAME
  cli, sim, out, *groups = ARGV
  groups = HardenProbe::GROUPS if groups.empty?
  raise "unknown group #{groups - HardenProbe::GROUPS}" unless (groups - HardenProbe::GROUPS).empty?
  HardenProbe.new(cli, sim, out).run(groups)
end
