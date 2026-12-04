#!/usr/bin/env ruby
# QA666 C1 in depth (Joe, 2026-11-27: "Keep testing").
# Question: which faults make TTR mark a qualified route `invalidated`? Source: Map.record sets invalidated for every
# trial with succeeded false, and a trial succeeds only when the run completed.
# Each case uses a fresh private copy of the reviewed QA map and traverses route qa-r1 (function qa-right, 1 Right press)
# on the Fixture oracle scene. Approved scope: throwaway QA routes on the oracle scene. At most 1 input per case.
#
# Usage: QA666_TTR_ROOT=TTR QA666_MAP=REVIEWED_MAP ruby c1_probe.rb AATV SIMULATOR_ID NEW_RUN_DIR
require_relative 'harden_probe'
require 'fileutils'

class C1Probe < HardenProbe
  def map_copy(name)
    dst = File.join(@root, '.local-work/qa666-runs', "maps-c1-#{@tag}-#{name}")
    FileUtils.cp_r(@base_map, dst); FileUtils.rm_f(dst + '/route-execution.lock'); FileUtils.chmod_R('go-rwx', dst)
    dst
  end

  def qual(dir)
    k = JSON.parse(File.read(dir + '/navigation-knowledge.json'))
    r = k['routes'].find { |x| x['id'] == 'qa-r1' }
    t = k['trials'].select { |x| x['routeID'] == 'qa-r1' }.last
    { 'qualification' => r['qualification'], 'lastTrial' => t && t.slice('id', 'succeeded', 'evidenceVerified', 'evidenceIDs') }
  end

  def launch_oracle
    system('xcrun', 'simctl', 'terminate', @sim, @bundle, out: File::NULL, err: File::NULL)
    a = raw('fixture', 'launch', '--simulator-udid', @sim, '--scene', 'oracle')
    a = raw('fixture', 'launch', '--simulator-udid', @sim, '--scene', 'oracle') unless a['success']
    @launched = true; sleep 3
    a
  end

  def ensure_session
    return if @session && state_of(@session) == 'ready'
    connect_session; wait_state(@session, 120) { |x| x == 'ready' }
  end

  def traverse(dir)
    @map = dir
    inputs_during { rt('traverse', '--function', 'qa-right', '--policy-version', POLICY) }
  end

  def view(r, dir)
    d = r['data'] || {}
    o = d['outcome'] || {}
    { 'exit' => r['exit'], 'success' => r['success'], 'inputsSent' => r['inputsSent'], 'stop' => o['stopReason'] || o['reason'],
      'note' => d['note'].to_s[0, 160], 'error' => r['error'] }.merge(qual(dir))
  end

  def case_run(name, expect_qualified:)
    dir = map_copy(name)
    before = qual(dir)
    result = yield(dir)
    after = qual(dir)
    probe('c1', name, :observe, expect_session: true) { result.merge('before' => before['qualification'], 'expectQualifiedAfter' => expect_qualified, 'qualifiedAfter' => after['qualification']) }
  end

  def group_c1
    @tag = SecureRandom.hex(3)
    probe('c1', 'base map', :observe) { qual(@base_map) }
    launch_oracle; ensure_session
    case_run('C1.0 control: healthy traverse from origin', expect_qualified: true) { |d| view(traverse(d), d) }
    launch_oracle; ensure_session; press_raw(@session, 'right'); sleep 1
    case_run('C1.1 focus not at route origin (0 inputs expected)', expect_qualified: true) { |d| view(traverse(d), d) }
    system('xcrun', 'simctl', 'terminate', @sim, @bundle, out: File::NULL, err: File::NULL); sleep 2
    case_run('C1.2 Fixture not running (0 inputs expected)', expect_qualified: true) { |d| view(traverse(d), d) }
    launch_oracle; ensure_session
    case_run('C1.3 Fixture terminated 0.2 s after traverse start', expect_qualified: true) do |d|
      t = Thread.new { traverse(d) }
      sleep 0.2; system('xcrun', 'simctl', 'terminate', @sim, @bundle, out: File::NULL, err: File::NULL)
      view(t.value, d)
    end
    launch_oracle; ensure_session
    case_run('C1.4 emergency stop 0.2 s after traverse start', expect_qualified: true) do |d|
      t = Thread.new { traverse(d) }
      sleep 0.2; e = mcall('control.emergency_stop')
      view(t.value, d).merge('estop' => e['success'])
    end
    launch_oracle; ensure_session
    case_run('C1.5 session closed before traverse', expect_qualified: true) do |d|
      close(@session); r = traverse_closed(d); view(r, d)
    end
    case_run('C1.6 requalify after an environment fault', expect_qualified: true) do |d|
      launch_oracle; system('xcrun', 'simctl', 'terminate', @sim, @bundle, out: File::NULL, err: File::NULL); sleep 2
      ensure_session
      first = view(traverse(d), d)
      q = rt('qualify', '--route-id', 'qa-r1', '--reviewer', 'qa666-c1-test', '--policy-version', POLICY, map: d, device: false)
      { 'afterFault' => first['qualification'], 'requalify' => q.slice('exit', 'success', 'error') }.merge(qual(d))
    end
  ensure
    @mcp&.close; @mcp = nil
  end

  # Traverse with the old session ID after it closed.
  def traverse_closed(dir)
    old = @last_closed = @session || @last_session
    @map = dir
    rt('traverse', '--function', 'qa-right', '--policy-version', POLICY, session: old || fake)
  end

  def connect_session
    r = super; @last_session = @session; r
  end
end

if __FILE__ == $PROGRAM_NAME
  cli, sim, out = ARGV
  p = C1Probe.new(cli, sim, out)
  p.instance_variable_set(:@base_map, ENV.fetch('QA666_MAP'))
  p.run(['c1'])
end
