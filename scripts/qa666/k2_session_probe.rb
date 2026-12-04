#!/usr/bin/env ruby
# QA666 K2 diagnosis (Joe, 2026-11-27: "Yes keep going").
# Question: what keeps a Simulator remote session open after its client stops, and how can a caller find and end it?
# Variants:
#  V1 idle session: does it expire without input? (samples at 0, 30, 60, 120 s)
#  V2 2nd connect while 1 session is open
#  V3 disconnect with an unknown session ID (the real session must stay)
#  V4 discovery: can readiness or status name the open session ID?
#  V5 MCP helper exits (stdin closed, then TERM) after it opened a session
#  V6 double disconnect, and status of a closed session
#  V7 press on a closed session (must refuse, 0 inputs)
# Every session opened here is closed in an ensure block. No Home press, no restart.
#
# Usage: QA666_TTR_ROOT=TTR_WORKTREE ruby k2_session_probe.rb AATV SIMULATOR_ID NEW_RUN_DIRECTORY [V...]
require_relative 'harden_probe'

class K2Probe < HardenProbe
  def readiness_view
    r = raw('simulator', 'readiness', '--simulator-udid', @sim)['data'] || {}
    { 'can_run' => r['can_run'], 'ownership' => (r['ownership'] || []).map { |o| o.slice('state', 'source', 'operation_id', 'owner', 'kind') } }
  end

  def status_view
    s = raw('status')['data'] || {}
    { 'connection' => s['connectionStatus'], 'commandActive' => s['commandActive'] }
  end

  def open_session(label)
    r = connect_session
    s, seen = wait_state(@session, 120) { |x| x && x != 'starting' }
    @opened << @session if @session
    { 'connect' => r.slice('exit', 'success', 'error', 'ms'), 'session' => @session, 'state' => s, 'seen' => seen, 'label' => label }
  end

  def v1
    o = open_session('idle')
    samples = []
    t0 = Process.clock_gettime(Process::CLOCK_MONOTONIC)
    [0, 30, 60, 120].each do |at|
      sleep [at - (Process.clock_gettime(Process::CLOCK_MONOTONIC) - t0), 0].max
      samples << { 'at' => at, 'state' => state_of(o['session']), 'readiness' => readiness_view }
    end
    probe('k2', 'V1 idle session for 120 s', :observe, expect_session: true) { o.merge('samples' => samples) }
    probe('k2', 'V1 close', :observe) { close(o['session']) }
  end

  def v2
    a = open_session('first')
    second = nil
    probe('k2', 'V2 2nd connect while 1 is open', :refuse, expect_session: true) do
      r = raw('simulator', 'remote', 'connect', '--simulator-udid', @sim)
      second = r.dig('data', 'operationID'); @opened << second if second
      r.merge('secondSession' => second, 'firstState' => state_of(a['session']), 'readiness' => readiness_view)
    end
    probe('k2', 'V2 close 2nd (if any)', :observe, expect_session: true) { second && second != a['session'] ? close(second) : 'none' }
    probe('k2', 'V2 close 1st', :observe) { close(a['session']) }
  end

  def v3
    a = open_session('real')
    probe('k2', 'V3 disconnect unknown session ID', :refuse, expect_session: true) do
      raw('simulator', 'remote', 'disconnect', '--simulator-udid', @sim, '--session', fake).merge('realState' => state_of(a['session']))
    end
    probe('k2', 'V4 discovery: readiness and status name the session', :observe, expect_session: true) do
      rv = readiness_view
      { 'session' => a['session'], 'readiness' => rv, 'status' => status_view,
        'readinessNamesIt' => JSON.generate(rv).downcase.include?(a['session'].to_s.downcase) }
    end
    probe('k2', 'V3 close', :observe) { close(a['session']) }
  end

  def v5
    helper = File.join(File.dirname(@cli), 'tvtestrig-mcp')
    c = TTRMCPClient.new(helper, project: @root); c.start
    r = c.call('simulator.remote', { 'simulator_udid' => @sim, 'action' => 'connect' }, timeout: 120)
    sc = r.dig('result', 'structuredContent') || {}
    text = (r.dig('result', 'content') || []).map { |x| x['text'] }.join
    sid = sc['operationID'] || sc.dig('result', 'operationID') || text[/[0-9A-F]{8}-[0-9A-F-]{27}/i]
    @opened << sid if sid
    wait_state(sid, 120) { |x| x && x != 'starting' } if sid
    pid = c.instance_variable_get(:@wait).pid
    c.instance_variable_get(:@in).close rescue nil
    sleep 3
    alive = (Process.kill(0, pid) rescue false)
    Process.kill('TERM', pid) rescue nil if alive
    sleep 5
    probe('k2', 'V5 MCP helper exits after it opened a session', :observe, expect_session: true) do
      { 'session' => sid, 'connectKeys' => sc.keys.first(8), 'helperAliveAfterStdinClose' => alive,
        'stateAfterExit' => sid && state_of(sid), 'readiness' => readiness_view }
    end
    probe('k2', 'V5 close orphan', :observe) { sid ? close(sid) : 'no session id' }
  end

  def v6
    a = open_session('double')
    probe('k2', 'V6 first disconnect', :observe, expect_session: true) { close(a['session']) }
    probe('k2', 'V6 2nd disconnect of closed session', :observe) { raw('simulator', 'remote', 'disconnect', '--simulator-udid', @sim, '--session', a['session']) }
    probe('k2', 'V6 status of closed session', :observe) { raw('simulator', 'remote', 'status', '--simulator-udid', @sim, '--session', a['session']) }
    probe('k2', 'V7 press on closed session', :refuse) { press_raw(a['session'], 'right') }
  end

  # Close only sessions that still report a live state. TTR keeps status only for the latest session;
  # an older closed session returns commandRejected (K3), so a nil state is not a reason to wait.
  def close_live
    @opened.to_a.uniq.each do |s|
      st = s && state_of(s)
      close(s) if st && st != 'closed'
    end
    @opened = []
  end

  VARIANTS = %w[v2 v3 v5 v6 v1].freeze

  def run_k2(list)
    @opened = []
    save(@out + '/meta.json', { 'schema' => 1, 'executor' => 'Maximum-mini-NUIAK QA666 K2', 'variants' => list,
                                'ttrRevision' => `git -C #{@root} rev-parse HEAD`.strip, 'startHealth' => health })
    list.each do |v|
      begin
        send(v)
      rescue => e
        probe('k2', "#{v} aborted: #{e.class}", :observe) { { 'exception' => e.message[0, 300] } }
      ensure
        close_live
      end
    end
  ensure
    close_live rescue nil
    save(@out + '/summary.json', { 'verdicts' => @rows.group_by { |r| r['verdict'] }.transform_values(&:size), 'endHealth' => health })
  end
end

if __FILE__ == $PROGRAM_NAME
  cli, sim, out, *vs = ARGV
  vs = K2Probe::VARIANTS if vs.empty?
  K2Probe.new(cli, sim, out).run_k2(vs)
end
