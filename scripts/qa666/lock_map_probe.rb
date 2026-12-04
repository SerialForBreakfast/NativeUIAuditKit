#!/usr/bin/env ruby
# QA666 map lock, concurrency and damaged map files (Joe, 2026-11-27: "Keep going").
# Source: RouteMapExecutionLock opens route-execution.lock with O_CREAT|O_NOFOLLOW and takes flock(LOCK_EX|LOCK_NB).
# Group lock (live, oracle scene, route qa-r1 = 1 Right press, approved throwaway QA routes):
#   L.1 2 traverses at the same time on 1 map copy: expect 1 resourceContended, 1 input in total.
#   L.2 another process holds the flock: expect refusal, 0 inputs.
#   L.3 lock file is a symlink: expect refusal, 0 inputs.
#   L.4 lock path is a folder: expect refusal, 0 inputs.
#   L.5 2 traverses at the same time on 2 copies of 1 map (no shared lock), 1 session: count inputs.
# Group mapfile (offline, no session, no input): `route status` and `route qualify` on damaged map files.
#
# Usage: QA666_TTR_ROOT=TTR QA666_MAP=REVIEWED_MAP ruby lock_map_probe.rb AATV SIMULATOR_ID NEW_RUN_DIR [lock] [mapfile]
require_relative 'storage_probe'

class LockMapProbe < StorageProbe
  def map_copy(name)
    dst = File.join(@root, '.local-work/qa666-runs', "maps-lock-#{@tag}-#{name[0, 3].tr('.', '')}-#{SecureRandom.hex(2)}")
    FileUtils.cp_r(@base_map, dst); FileUtils.rm_f(dst + '/route-execution.lock'); FileUtils.chmod_R('go-rwx', dst)
    dst
  end

  def short(r)
    d = r['data'] || {}
    o = d['outcome'] || {}
    { 'exit' => r['exit'], 'success' => r['success'], 'code' => (r['error'] || {})['code'], 'error' => (r['error'] || {})['message'].to_s[0, 160],
      'stop' => o['stopReason'] || o['reason'], 'ms' => r['ms'] }
  end

  def traverse_on(dir)
    rt('traverse', '--function', 'qa-right', '--policy-version', POLICY, map: dir)
  end

  def live_case(name, expect_inputs)
    launch_oracle; ensure_session
    a = remote_seq(@session).to_i
    v = yield
    sent = remote_seq(@session).to_i - a
    probe('lock', name, :observe, expect_session: true) { v.merge('inputsSent' => sent, 'expectInputs' => expect_inputs, 'inputsOK' => sent == expect_inputs) }
  end

  def group_lock
    @tag = SecureRandom.hex(3)
    live_case('L.1 2 traverses at once, 1 map copy', 1) do
      d = map_copy('L.1')
      a = Thread.new { traverse_on(d) }; b = Thread.new { traverse_on(d) }
      ra = a.value; rb = b.value
      { 'a' => short(ra), 'b' => short(rb), 'trials' => trial_count(d) }
    end
    live_case('L.2 other process holds the flock', 0) do
      d = map_copy('L.2')
      f = File.open(d + '/route-execution.lock', File::CREAT | File::RDWR, 0o600); f.flock(File::LOCK_EX)
      r = traverse_on(d)
      f.flock(File::LOCK_UN); f.close
      short(r).merge('trials' => trial_count(d))
    end
    live_case('L.3 lock file is a symlink', 0) do
      d = map_copy('L.3'); File.write(d + '/lock-target', ''); File.symlink('lock-target', d + '/route-execution.lock')
      short(traverse_on(d)).merge('targetSize' => File.size(d + '/lock-target'))
    end
    live_case('L.4 lock path is a folder', 0) do
      d = map_copy('L.4'); Dir.mkdir(d + '/route-execution.lock', 0o700)
      short(traverse_on(d))
    end
    live_case('L.5 2 traverses at once, 2 copies of 1 map, 1 session', 1) do
      d1 = map_copy('L.5'); d2 = map_copy('L.5')
      a = Thread.new { traverse_on(d1) }; b = Thread.new { traverse_on(d2) }
      ra = a.value; rb = b.value
      { 'a' => short(ra), 'b' => short(rb), 'trialsA' => trial_count(d1), 'trialsB' => trial_count(d2) }
    end
    close(@session)
  end

  # ---------------------------------------------------------------- damaged map files (offline)
  def damaged(name)
    d = map_copy(name)
    path = d + '/navigation-knowledge.json'
    yield path, JSON.parse(File.read(path))
    File.chmod(0o600, path) if File.file?(path) && !File.symlink?(path)
    s = raw('route', 'status', '--map-dir', d, limit: 90)
    q = raw('route', 'qualify', '--route-id', 'qa-r1', '--reviewer', 'qa666-map-test', '--policy-version', POLICY, '--map-dir', d, limit: 90)
    probe('mapfile', name, :refuse) do
      s.merge('statusShort' => short(s), 'qualify' => short(q), 'routes' => routes_view(s), 'fileBytes' => (File.size(path) rescue nil))
    end
  end

  def group_mapfile
    @tag = SecureRandom.hex(3)
    damaged('M.1 truncated at half') { |p, _| b = File.binread(p); File.binwrite(p, b[0, b.size / 2]) }
    damaged('M.2 empty file') { |p, _| File.write(p, '') }
    damaged('M.3 JSON null') { |p, _| File.write(p, 'null') }
    damaged('M.4 revision is -1') { |p, k| File.write(p, JSON.generate(k.merge('revision' => -1))) }
    damaged('M.5 revision above UInt64') { |p, k| File.write(p, JSON.generate(k).sub(/"revision":\d+/, '"revision":18446744073709551616')) }
    damaged('M.6 2 routes with id qa-r1') { |p, k| k['routes'] << k['routes'].first.dup; File.write(p, JSON.generate(k)) }
    damaged('M.7 route lists a missing transition') { |p, k| k['routes'].first['transitionIDs'] = ['qa-no-such-transition']; File.write(p, JSON.generate(k)) }
    damaged('M.8 nesting depth 100,000') { |p, k| File.write(p, JSON.generate(k).sub('{', '{"qaDeep":' + '[' * 100_000 + ']' * 100_000 + ',')) }
    damaged('M.9 64 MB padding field') { |p, k| File.write(p, JSON.generate(k.merge('qaPad' => 'a' * 64 * 1024 * 1024))) }
    damaged('M.10 invalid UTF-8 byte in a route id') { |p, k| File.binwrite(p, JSON.generate(k).b.sub('"qa-r1"'.b, "\"qa-r1\xFF\"".b)) }
    damaged('M.11 duplicate key, 2nd qualification candidate') do |p, k|
      File.write(p, JSON.generate(k).sub('"qualification":"qualified"', '"qualification":"qualified","qualification":"candidate"'))
    end
    # A FIFO can block a reader. A helper opens it for writing and closes it (EOF) every 5 s, so no read stays stuck.
    fifo = nil; stop = false; unblocks = 0
    helper = Thread.new do
      until stop
        sleep 5
        next unless fifo && File.pipe?(fifo)
        begin
          File.open(fifo, File::WRONLY | File::NONBLOCK) { unblocks += 1 }
        rescue Errno::ENXIO, Errno::ENOENT
          nil
        end
      end
    end
    damaged('M.12 file is a FIFO (helper sends EOF every 5 s)') { |p, _| FileUtils.rm_f(p); system('mkfifo', '-m', '600', p); fifo = p }
    stop = true; helper.join(10)
    probe('mapfile', 'M.12 helper EOF count (0 = TTR never blocked on the FIFO)', :observe) { { 'unblocks' => unblocks } }
  end
end

if __FILE__ == $PROGRAM_NAME
  cli, sim, out, *groups = ARGV
  p = LockMapProbe.new(cli, sim, out)
  p.instance_variable_set(:@base_map, ENV.fetch('QA666_MAP'))
  p.run(groups.empty? ? %w[mapfile lock] : groups)
end
