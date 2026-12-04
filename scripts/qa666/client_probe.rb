#!/usr/bin/env ruby
# QA666 client aborts, socket load, argument values and diagnostics growth (Joe, 2026-11-27: "Keepngoing").
# Groups:
#   args   (offline) bad --timeout-ms and --project values on `status` and `simulator readiness`.
#   load   (offline) 10, 30 and 60 parallel read-only aatv calls; count failures and app health.
#   disk   (offline) files and bytes that 20 readiness calls add under Diagnostics/Runtime/SimulatorDiagnostics.
#   abort  (live, oracle scene, route qa-r1 = 1 Right press, approved throwaway QA routes)
#          SIGKILL the aatv client 0.5, 1.5 and 3.0 s after traverse start, and close its stdout pipe early.
#          Record: inputs sent, trials written, route qualification, and whether the app finishes the command.
#
# Usage: QA666_TTR_ROOT=TTR QA666_MAP=REVIEWED_MAP ruby client_probe.rb AATV SIMULATOR_ID NEW_RUN_DIR [args] [load] [disk] [abort]
require_relative 'lock_map_probe'

class ClientProbe < LockMapProbe
  def group_args
    [['--timeout-ms 0', ['--timeout-ms', '0']], ['--timeout-ms -1', ['--timeout-ms', '-1']], ['--timeout-ms 1', ['--timeout-ms', '1']],
     ['--timeout-ms 99999999999999999999', ['--timeout-ms', '99999999999999999999']], ['--timeout-ms abc', ['--timeout-ms', 'abc']],
     ['--timeout-ms 1e3', ['--timeout-ms', '1e3']], ['--timeout-ms twice', ['--timeout-ms', '5000', '--timeout-ms', '1']]].each do |name, t|
      probe('args', "status #{name}", :observe) { raw(*t, 'status', timeout_ms: nil).tap { |r| r.delete('data') } }
    end
    rel = Pathname.new(@root).relative_path_from(Pathname.new(Dir.pwd)).to_s
    link = File.join(@root, '.local-work/qa666-runs', "qa-root-link-#{SecureRandom.hex(2)}"); File.symlink(@root, link)
    spaced = File.join(@root, '.local-work/qa666-runs', "qa root spaces #{SecureRandom.hex(2)}"); Dir.mkdir(spaced, 0o700)
    { '--project relative path' => rel, '--project symlink to the worktree' => link, '--project trailing slash' => @root + '/',
      '--project with ..' => @root + '/Diagnostics/..', '--project empty string' => '', '--project folder with spaces (not a TTR project)' => spaced,
      '--project file' => @root + '/Diagnostics/README.md' }.each do |name, path|
      probe('args', "status #{name}", :observe) { raw('status', project: path).tap { |r| r.delete('data') } }
    end
  end

  def group_load
    [10, 30, 60].each do |n|
      t0 = Process.clock_gettime(Process::CLOCK_MONOTONIC)
      rs = n.times.map { |i| Thread.new { i.even? ? raw('status') : raw('simulator', 'readiness', '--simulator-udid', @sim) } }.map(&:value)
      wall = ((Process.clock_gettime(Process::CLOCK_MONOTONIC) - t0) * 1000).round
      probe('load', "#{n} parallel read-only calls", :observe) do
        ms = rs.map { |r| r['ms'].to_i }.sort
        { 'ok' => rs.count { |r| r['success'] == true }, 'failed' => rs.count { |r| r['success'] != true }, 'wallMs' => wall,
          'p50Ms' => ms[ms.size / 2], 'maxMs' => ms.last, 'errors' => rs.map { |r| r['error'].is_a?(Hash) ? r['error']['code'] : r['error'] }.compact.uniq.first(5) }
      end
    end
  end

  def diag_dir
    File.join(@root, 'Diagnostics/Runtime/SimulatorDiagnostics')
  end

  def diag_stats
    folders = Dir[diag_dir + '/*']
    { 'folders' => folders.size, 'readinessFolders' => folders.count { |f| File.basename(f).start_with?('readiness-') },
      'bytes' => `du -sk #{diag_dir.shellescape}`.to_i * 1024, 'oldest' => folders.map { |f| File.mtime(f) }.min&.utc&.iso8601 }
  end

  def group_disk
    a = diag_stats
    20.times { raw('simulator', 'readiness', '--simulator-udid', @sim) }
    b = diag_stats
    probe('disk', '20 readiness calls: growth under SimulatorDiagnostics', :observe) do
      { 'before' => a, 'after' => b, 'foldersAdded' => b['folders'] - a['folders'], 'bytesAdded' => b['bytes'] - a['bytes'],
        'bytesPerCall' => (b['bytes'] - a['bytes']) / 20, 'retentionSeen' => b['folders'] - a['folders'] < 20 }
    end
  end

  # ---------------------------------------------------------------- client aborts (live)
  def traverse_argv(dir)
    [@cli, '--project', @root, '--json', '--timeout-ms', '30000', 'route', 'traverse', '--function', 'qa-right', '--policy-version', POLICY,
     '--map-dir', dir, '--simulator-udid', @sim, '--session', @session]
  end

  def wait_idle(seconds)
    t0 = Process.clock_gettime(Process::CLOCK_MONOTONIC)
    loop do
      s = raw('status')['data'] || {}
      return ((Process.clock_gettime(Process::CLOCK_MONOTONIC) - t0) * 1000).round if s['commandActive'] == false && s['queuedCommandCount'] == 0
      return nil if Process.clock_gettime(Process::CLOCK_MONOTONIC) - t0 > seconds
      sleep 0.5
    end
  end

  def abort_case(name)
    launch_oracle; ensure_session
    d = map_copy(name)
    n0 = trial_count(d); a = remote_seq(@session).to_i
    info = yield(d)
    idle_ms = wait_idle(60)
    sleep 2
    sent = remote_seq(@session).to_i - a
    probe('abort', name, :observe, expect_session: true) do
      info.merge('inputsSent' => sent, 'trialsBefore' => n0, 'trialsAfter' => trial_count(d), 'qualification' => qual(d)['qualification'],
                 'lastTrial' => qual(d)['lastTrial'], 'appIdleAfterMs' => idle_ms, 'lockLeft' => File.exist?(d + '/route-execution.lock'))
    end
    # A 2nd traverse on the same copy shows whether the kill left the lock or the route in a bad state.
    probe('abort', "#{name}: next traverse on the same map", :observe, expect_session: true) do
      launch_oracle; ensure_session
      short(traverse_on(d)).merge('qualification' => qual(d)['qualification'])
    end
  end

  def group_abort
    @tag = SecureRandom.hex(3)
    [0.5, 1.5, 3.0].each do |delay|
      abort_case("A.#{delay} SIGKILL client #{delay} s after start") do |d|
        pid = Process.spawn(*traverse_argv(d), out: File::NULL, err: File::NULL)
        sleep delay; Process.kill('KILL', pid) rescue nil
        _, st = Process.wait2(pid)
        { 'clientSignal' => st.termsig, 'killedAtS' => delay }
      end
    end
    abort_case('A.pipe client stdout closed at start (reader gone)') do |d|
      r, w = IO.pipe
      pid = Process.spawn(*traverse_argv(d), out: w, err: File::NULL); w.close; r.close
      _, st = Process.wait2(pid)
      { 'clientExit' => st.exitstatus, 'clientSignal' => st.termsig }
    end
    close(@session)
  end
end

if __FILE__ == $PROGRAM_NAME
  require 'pathname'
  require 'shellwords'
  cli, sim, out, *groups = ARGV
  p = ClientProbe.new(cli, sim, out)
  p.instance_variable_set(:@base_map, ENV.fetch('QA666_MAP'))
  p.run(groups.empty? ? %w[args load disk] : groups)
end
