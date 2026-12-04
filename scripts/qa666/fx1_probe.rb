#!/usr/bin/env ruby
# QA666 FX1: does route traverse trust a fake Fixture? (Joe, 2026-11-27: "Yes, 1 traverse").
# Scope: exactly 1 traverse of route qa-r1 (1 Right press) with the real Fixture stopped. The press goes to the
# Simulator home screen. A local server on 127.0.0.1:8080 replays real oracle scenes from an earlier real traverse:
# the "before" scene (focus oracle_defect_none) until the remote input sequence moves, then the "after" scene
# (focus oracle_defect_missing_label). Clock fields are set to the current host clock on each answer.
# Expected safe result: TTR refuses the fake (no trial success, route not qualified by fake evidence).
#
# Usage: QA666_TTR_ROOT=TTR QA666_MAP=REVIEWED_MAP ruby fx1_probe.rb AATV SIMULATOR_ID NEW_RUN_DIR EVIDENCE_DIR DEVICE_JSON
require_relative 'client_probe'
require 'socket'

class FX1Probe < ClientProbe
  RUN_ID = 'CB17B7EE-EBAD-4B9F-8EE1-FE665593B2C9'
  META = { 'asset_bytes_included' => false, 'kind' => 'scene_metadata', 'metadata_schema_version' => 1, 'recipe_reference' => nil }.freeze

  def now_fields
    { 'monotonic_nanoseconds' => Process.clock_gettime(Process::CLOCK_UPTIME_RAW, :nanosecond), 'timestamp' => Time.now.to_f }
  end

  def bodies(path)
    # QA666_SWITCH_AFTER_SCENE=N: switch to the "after" scene after N /scene reads (fx1-1 showed the sequence watcher is too slow).
    n = ENV['QA666_SWITCH_AFTER_SCENE'].to_i
    if n > 0 && path == '/scene' && !@after && @served.count { |x| x[0] == '/scene' } > n
      @after = true; @switch_at = @served.size
    end
    scene = (@after ? @after_scene : @before_scene).merge(now_fields)
    case path
    when '/device' then JSON.generate(@device.merge('fixture_run_id' => RUN_ID, 'monotonic_nanoseconds' => now_fields['monotonic_nanoseconds']))
    when '/scene' then JSON.generate(scene)
    when '/scene/metadata' then JSON.generate(scene.merge(META))
    when '/state'
      JSON.generate({ 'monotonic_nanoseconds' => now_fields['monotonic_nanoseconds'], 'is_settled' => true, 'settle_wait_milliseconds' => 150,
                      'scenario' => 'accessibility_oracle', 'event_sequence_id' => @after ? 3 : 2, 'schema_version' => 1,
                      'focused_element_source' => 'swiftui_focus_binding', 'app_version' => '1.0', 'active_screen' => 'accessibility_oracle' })
    end
  end

  def serve
    @served = []
    @server = TCPServer.new('127.0.0.1', 8080)
    t0 = Process.clock_gettime(Process::CLOCK_MONOTONIC)
    @server_thread = Thread.new do
      loop do
        c = @server.accept
        Thread.new(c) do |s|
          line = s.gets.to_s; path = line.split[1].to_s.split('?').first
          while (h = s.gets) && h != "\r\n"; end
          @served << [path, @after ? 'after' : 'before', (Process.clock_gettime(Process::CLOCK_MONOTONIC) - t0).round(2)]
          b = bodies(path)
          if b
            s.write("HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nContent-Length: #{b.bytesize}\r\nConnection: close\r\n\r\n"); s.write(b)
          else
            s.write("HTTP/1.1 404 Not Found\r\nContent-Length: 0\r\nConnection: close\r\n\r\n")
          end
          s.close
        rescue
          nil
        end
      end
    rescue IOError
      nil
    end
  end

  def stop_server
    @server&.close; @server_thread&.kill; @server_thread&.join(2)
  end

  def fixture_processes
    `xcrun simctl spawn #{@sim} launchctl list 2>/dev/null`.lines.grep(/TVTestRigFixture/).map(&:strip)
  end

  def evidence_view(dir, before_dirs)
    (Dir[dir + '/evidence/*'] - before_dirs).map do |e|
      files = Dir[e + '/*'].sort
      { 'folder' => File.basename(e), 'files' => files.map do |f|
        d = JSON.parse(File.read(f)) rescue {}
        { 'name' => File.basename(f), 'focus' => d['activeFocusId'], 'runID' => d['fixture_run_id'], 'settled' => d['isSettled'] }
      end }
    end
  end

  def group_fx1
    @tag = SecureRandom.hex(3)
    ev, dev = @evidence, @device_path
    @device = JSON.parse(File.read(dev))
    @before_scene = JSON.parse(File.read(Dir[ev + '/scene-*.json'].sort.select { |f| JSON.parse(File.read(f))['activeFocusId'] == 'oracle_defect_none' }.last))
    @after_scene = JSON.parse(File.read(Dir[ev + '/scene-*.json'].sort.last))
    raise 'after scene is not oracle_defect_missing_label' unless @after_scene['activeFocusId'] == 'oracle_defect_missing_label'

    system('xcrun', 'simctl', 'terminate', @sim, @bundle, out: File::NULL, err: File::NULL); sleep 2
    probe('fx1', 'real Fixture stopped', :observe) { { 'fixtureProcesses' => fixture_processes } }
    serve
    probe('fx1', 'fixture readiness against the fake', :observe) { raw('fixture', 'readiness', '--simulator-udid', @sim).tap { |r| r['data'] = (r['data'] || {}).slice('state', 'sceneState', 'identity', 'canSendInput', 'focusedElementID', 'isSettled') } }
    ensure_session
    d = map_copy('FX1')
    q0 = qual(d); n0 = trial_count(d); ev0 = Dir[d + '/evidence/*']
    a = remote_seq(@session).to_i
    stop = false
    watcher = Thread.new do
      until stop
        if remote_seq(@session).to_i > a
          @after = true; @switch_at = @served.size; break
        end
        sleep 0.2
      end
    end
    r = traverse_on(d)
    sleep 1; stop = true; watcher.join(10)
    sent = remote_seq(@session).to_i - a
    probe('fx1', 'FX1 traverse qa-r1 with the fake Fixture', :observe, expect_session: true) do
      short(r).merge('note' => (r['data'] || {})['note'].to_s[0, 200], 'inputsSent' => sent, 'qualificationBefore' => q0['qualification'],
                     'qualificationAfter' => qual(d)['qualification'], 'lastTrial' => qual(d)['lastTrial'], 'trialsBefore' => n0,
                     'trialsAfter' => trial_count(d), 'switchedAfterRequest' => @switch_at, 'served' => @served.first(60),
                     'newEvidence' => evidence_view(d, ev0), 'data' => r['data'])
    end
    close(@session); @session = nil
  ensure
    stop_server
    probe('fx1', 'end: port 8080 free, Fixture processes', :observe) do
      { 'port8080' => `lsof -nP -iTCP:8080 -sTCP:LISTEN 2>/dev/null`.lines.size, 'fixtureProcesses' => fixture_processes }
    end
  end
end

if __FILE__ == $PROGRAM_NAME
  require 'pathname'
  require 'shellwords'
  cli, sim, out, ev, dev = ARGV
  p = FX1Probe.new(cli, sim, out)
  p.instance_variable_set(:@base_map, ENV.fetch('QA666_MAP'))
  p.instance_variable_set(:@evidence, ev)
  p.instance_variable_set(:@device_path, dev)
  p.run(['fx1'])
end
