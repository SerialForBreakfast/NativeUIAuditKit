#!/usr/bin/env ruby
# QA666 IN1 diagnosis (Joe, 2026-11-27: "Yes keep going").
# Hypothesis: the SDK recorder sets a sticky producerQueueGap flag when 1 UI event is lost.
# Every later intent then refuses with stale_observation_or_route_origin (sub-check sdk_event_gap_or_unknown).
# This probe sends no remote input and opens no session. It launches the Fixture with several argument sets
# and reads the raw SDK archive (/diagnostics/sdk) and 1 sdk snapshot for each launch.
#
# Usage: QA666_TTR_ROOT=TTR_WORKTREE ruby in1_gap_probe.rb AATV SIMULATOR_ID NEW_RUN_DIRECTORY
ttr = ENV.fetch('QA666_TTR_ROOT')
require File.join(ttr, 'Scripts/run-haiku-watchlist')
require 'open3'
require 'json'
require 'base64'
require 'securerandom'
require File.join(ttr, 'Scripts/lib/watchlist-recipe')

class GapProbe < NorthstarTrial
  include WatchlistRecipe
  CASES = {
    'northstar+layout' => ['--fixture-northstar', '--fixture-sdk-layout'],
    'northstar' => ['--fixture-northstar'],
    'default' => []
  }.freeze

  def archive_view(t0)
    a = get('/diagnostics/sdk')
    ev = a['events'] || []
    gaps = ev.select { |e| e['name'] == 'ui.queue.gap' }
    { 't' => (Process.clock_gettime(Process::CLOCK_MONOTONIC) - t0).round(2), 'latestSequence' => a['latestSequence'],
      'dropped' => a['droppedEvents'], 'evicted' => a['historyEvictedEvents'], 'producerQueueGap' => a['producerQueueGap'],
      'retained' => ev.size, 'gapEvents' => gaps.map { |e| { 'seq' => e['sequence'], 'fields' => e['fields'] } }.first(5),
      'firstSeq' => ev.first&.dig('sequence') }
  rescue => e
    { 'error' => e.message[0, 120] }
  end

  def launch_case(name, args)
    system('xcrun', 'simctl', 'terminate', @sim, @bundle, out: File::NULL, err: File::NULL)
    @launched = false
    t0 = Process.clock_gettime(Process::CLOCK_MONOTONIC)
    timeline = []
    restart(args, nil) { a = (get('/diagnostics/sdk') rescue nil); a if a && a['runID'] && a['runID'] == @run }
    20.times { timeline << archive_view(t0); sleep 0.5 }
    s = (command('sdk', 'snapshot', '--endpoint', @endpoint, '--enrollment', @enroll) rescue { 'error' => $!.message[0, 200] })
    snap = s.slice('fresh', 'controlEventGap', 'producerDroppedEvents', 'producerHistoryEvictedEvents', 'currentFocusID', 'retainedEvents')
             .merge('issues' => (s['issues'] || []).map { |i| i['code'] }, 'scope' => s.dig('control', 'scope'), 'error' => s['error'])
    first_gap = timeline.find { |v| v['producerQueueGap'] }
    row = { 'case' => name, 'args' => args, 'runID' => @run, 'firstGapAt' => first_gap && first_gap['t'],
            'gapAtStart' => timeline.first['producerQueueGap'], 'timeline' => timeline, 'snapshot' => snap }
    File.open(@out + '/cases.jsonl', 'a') { |f| f.puts(JSON.generate(row)) }
    puts format('%-18s firstGapAt=%-6s final gap=%-5s dropped=%-4s gapEvents=%s snapshot controlEventGap=%s',
                name, row['firstGapAt'].inspect, timeline.last['producerQueueGap'], timeline.last['dropped'],
                timeline.last['gapEvents']&.size, snap['controlEventGap'])
    STDOUT.flush
    row
  end

  # Press phase: 1 session, Northstar scene; read the gap flags before and after each press.
  def connect
    r = command('simulator', 'remote', 'connect', '--simulator-udid', @sim); @session = r.fetch('operationID')
    wait_for(120) { command('simulator', 'remote', 'status', '--simulator-udid', @sim, '--session', @session)['state'] == 'ready' }
  end

  def disconnect
    return unless @session
    command('simulator', 'remote', 'disconnect', '--simulator-udid', @sim, '--session', @session) rescue nil
    wait_for(60) { command('simulator', 'remote', 'status', '--simulator-udid', @sim, '--session', @session)['state'] == 'closed' } rescue nil
    @session = nil
  end

  def snap_view
    s = command('sdk', 'snapshot', '--endpoint', @endpoint, '--enrollment', @enroll)
    s.slice('controlEventGap', 'producerDroppedEvents', 'producerHistoryEvictedEvents', 'controlAgeNanoseconds', 'controlPageComplete', 'currentFocusID')
     .merge('scope' => s.dig('control', 'scope'), 'revision' => s.dig('control', 'revision'), 'coverage' => s.dig('control', 'coverageComplete'),
            'ready' => s.dig('control', 'ready'), 'readiness' => s.dig('control', 'readiness'), 'gapEvents' => (s['events'] || []).count { |e| e['name'] == 'ui.queue.gap' })
  rescue => e
    { 'error' => e.message[0, 160] }
  end

  def press_phase
    system('xcrun', 'simctl', 'terminate', @sim, @bundle, out: File::NULL, err: File::NULL); @launched = false
    restart(['--fixture-northstar', '--fixture-sdk-layout'], WATCH)
    connect
    t0 = Process.clock_gettime(Process::CLOCK_MONOTONIC)
    steps = [['idle', nil], ['right', 'right'], ['idle 2 s', :wait], ['left', 'left'], ['right', 'right']]
    steps.each do |label, b|
      press(b) if b.is_a?(String)
      sleep 2 if b == :wait
      row = { 'step' => label, 'archive' => archive_view(t0), 'snapshot' => snap_view }
      File.open(@out + '/press.jsonl', 'a') { |f| f.puts(JSON.generate(row)) }
      a = row['archive']; sn = row['snapshot']
      puts format('%-9s queueGap=%-5s gapEvents=%-2s dropped=%-5s evicted=%-5s | snap gap=%-5s age_ms=%-6s focus=%s scope=%s',
                  label, a['producerQueueGap'], a['gapEvents']&.size, a['dropped'], a['evicted'], sn['controlEventGap'],
                  sn['controlAgeNanoseconds'] && (sn['controlAgeNanoseconds'] / 1e6).round, sn['currentFocusID'], sn['scope'])
      STDOUT.flush
    end
  ensure
    disconnect
  end

  # Trigger phase: launch without SDK snapshots, then snapshots without a session, then a session without input.
  def trigger_phase
    system('xcrun', 'simctl', 'terminate', @sim, @bundle, out: File::NULL, err: File::NULL); @launched = false
    restart(['--fixture-northstar', '--fixture-sdk-layout'], nil) { a = (get('/diagnostics/sdk') rescue nil); a if a && a['runID'] == @run }
    t0 = Process.clock_gettime(Process::CLOCK_MONOTONIC)
    log = lambda do |label|
      a = archive_view(t0); sn = label.include?('snapshot') ? snap_view : {}
      File.open(@out + '/trigger.jsonl', 'a') { |f| f.puts(JSON.generate('step' => label, 'archive' => a, 'snapshot' => sn)) }
      puts format('%-28s t=%-6s queueGap=%-5s gapEvents=%-25s latest=%-6s snapGap=%s', label, a['t'], a['producerQueueGap'],
                  a['gapEvents'].map { |g| [g['seq'], g.dig('fields', 'dropped')] }.inspect[0, 25], a['latestSequence'], sn['controlEventGap'].inspect)
      STDOUT.flush
    end
    3.times { |i| sleep 2; log.("archive only #{i}") }
    3.times { |i| sleep 1; log.("snapshot, no session #{i}") }
    connect
    3.times { |i| sleep 1; log.("snapshot, session #{i}") }
  ensure
    disconnect
  end

  # A/B: the same qualified route, bound to a fresh launch; arm B keeps a reader that flushes the UI queue every 0.3 s.
  def start_poller
    @poll_stop = false; @polls = 0; @poll_errors = []
    @poller = Thread.new do
      until @poll_stop
        begin
          get('/diagnostics/sdk'); @polls += 1
        rescue => e
          @poll_errors << e.message[0, 80]
        end
        sleep 0.3
      end
    end
  end

  def stop_poller
    @poll_stop = true; @poller&.join(5); @poller = nil
  end

  def ab_arm(name, qualified, poll)
    system('xcrun', 'simctl', 'terminate', @sim, @bundle, out: File::NULL, err: File::NULL); @launched = false
    restart(['--fixture-northstar', '--fixture-sdk-layout'], nil) { a = (get('/diagnostics/sdk') rescue nil); a if a && a['runID'] == @run }
    start_poller if poll
    wait_for(20) { (f = snap) && f['currentFocusID'] == WATCH } rescue nil
    target = structured_target
    press('right'); focused = snap
    dir = File.join(@out, name); Dir.mkdir(dir, 0o700)
    bind_watchlist(File.join(dir, 'map'), qualified, target, focused)
    before = get('/diagnostics/sdk').slice('producerQueueGap', 'droppedEvents', 'historyEvictedEvents')
    ledger0 = ledger['activations'].size
    result = begin
      run_intent(dir, File.join(dir, 'map'), snap)
    rescue => e
      { 'exception' => e.message[0, 300] }
    end
    row = { 'arm' => name, 'poller' => poll, 'polls' => @polls, 'pollErrors' => (@poll_errors || []).uniq.first(3), 'beforeIntent' => before,
            'state' => result['state'], 'reason' => result['reason'], 'deliveredInputs' => result['deliveredInputs'],
            'observedActivations' => result['observedActivations'], 'postcondition' => result['postcondition'],
            'exception' => result['exception'], 'ledgerDelta' => ledger['activations'].size - ledger0 }
    File.open(@out + '/ab.jsonl', 'a') { |f| f.puts(JSON.generate(row)) }
    puts JSON.generate(row); STDOUT.flush
  ensure
    stop_poller
  end

  def ab_phase
    qualified = ENV.fetch('QA666_QUALIFIED_MAP')
    restart(['--fixture-northstar', '--fixture-sdk-layout'], nil) { a = (get('/diagnostics/sdk') rescue nil); a if a && a['runID'] == @run }
    connect
    ab_arm('A-no-reader', qualified, false)
    ab_arm('B-reader-0.3s', qualified, true)
  ensure
    disconnect
  end

  def run
    return ab_phase if ARGV.include?('ab')
    return trigger_phase if ARGV.include?('trigger')
    ARGV.include?('press') ? press_phase : CASES.each { |n, a| launch_case(n, a) }
  ensure
    system('xcrun', 'simctl', 'terminate', @sim, @bundle, out: File::NULL, err: File::NULL)
    FileUtils.rm_f(Dir[@out + '/enroll-*.json'])
  end
end

if __FILE__ == $PROGRAM_NAME
  cli, sim, out = ARGV
  GapProbe.new(cli, sim, out).run
end
