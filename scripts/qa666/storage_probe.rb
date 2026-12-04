#!/usr/bin/env ruby
# QA666 storage faults around route traverse (Joe, 2026-11-27: "Keep trying new qa").
# TTR traverse order (NavigationRouteCommands.traverse): lock, load map, make evidence folder, observe, send input,
# then save the trial (Map.record, atomic write). A fault after the input can lose the trial of a sent input.
# Each case uses a fresh private copy of the reviewed QA map and route qa-r1 (1 Right press) on the Fixture oracle scene.
# Approved scope: throwaway QA routes on the oracle scene. At most 1 input per case.
#
# Usage: QA666_TTR_ROOT=TTR QA666_MAP=REVIEWED_MAP ruby storage_probe.rb AATV SIMULATOR_ID NEW_RUN_DIR
require_relative 'c1_probe'

class StorageProbe < C1Probe
  def knowledge(dir)
    JSON.parse(File.read(dir + '/navigation-knowledge.json'))
  end

  def trial_count(dir)
    (knowledge(dir)['trials'] || []).size
  rescue => e
    "unreadable: #{e.class}"
  end

  def storage_case(name)
    dir = map_copy(name)
    yield(:prepare, dir)
    n0 = trial_count(dir)
    r = yield(:run, dir)
    yield(:restore, dir)
    probe('storage', name, :observe, expect_session: true) do
      v = view(r, dir) rescue { 'viewError' => $!.message }
      v.merge('traverseSeconds' => r['traverseSeconds'], 'trialsBefore' => n0, 'trialsAfter' => trial_count(dir),
              'evidenceFolders' => Dir[dir + '/evidence/*'].size, 'sessionState' => state_of(@session))
    end
  end

  def group_storage
    @tag = SecureRandom.hex(3)
    launch_oracle; ensure_session
    storage_case('S.0 control: healthy traverse') { |phase, d| phase == :run ? traverse(d) : nil }
    launch_oracle; ensure_session
    storage_case('S.1 trial store full (10,000 trials)') do |phase, d|
      if phase == :prepare
        k = knowledge(d); t = k['trials'].select { |x| x['routeID'] == 'qa-r1' && x['succeeded'] }.last
        filler = (k['trials'].size...10_000).map { |i| t.merge('id' => "qa-fill-#{i}") }
        k['trials'] = filler + k['trials'] # keep the 3 latest real successes at the end
        k['revision'] += 1
        File.write(d + '/navigation-knowledge.json', JSON.generate(k)); File.chmod(0o600, d + '/navigation-knowledge.json')
      end
      phase == :run ? traverse(d) : nil
    end
    launch_oracle; ensure_session
    storage_case('S.2 map folder read-only before the run') do |phase, d|
      File.chmod(0o500, d) if phase == :prepare
      File.chmod(0o700, d) if phase == :restore
      phase == :run ? traverse(d) : nil
    end
    launch_oracle; ensure_session
    storage_case('S.3 map folder made read-only 0.3 s after start') do |phase, d|
      if phase == :run
        t = Thread.new { traverse(d) }
        sleep 0.3; File.chmod(0o500, d)
        t.value
      else
        File.chmod(0o700, d) if phase == :restore
        nil
      end
    end
    launch_oracle; ensure_session
    storage_case('S.4 evidence path is a file') do |phase, d|
      if phase == :prepare
        FileUtils.rm_rf(d + '/evidence'); File.write(d + '/evidence', 'qa'); File.chmod(0o600, d + '/evidence')
      end
      phase == :run ? traverse(d) : nil
    end
    launch_oracle; ensure_session
    storage_case('S.5 map file is a symlink to a copy') do |phase, d|
      if phase == :prepare
        FileUtils.mv(d + '/navigation-knowledge.json', d + '/real.json'); File.symlink('real.json', d + '/navigation-knowledge.json')
      end
      phase == :run ? traverse(d) : nil
    end
    close(@session)
  ensure
    Dir[File.join(@root, '.local-work/qa666-runs', "maps-storage-*")].each { |d| File.chmod(0o700, d) rescue nil }
  end

  # S.3 timing sweep: make the folder read-only later, so the fault falls between the input and the trial save.
  def group_storage2
    @tag = SecureRandom.hex(3)
    [0.8, 1.6, 2.4, 3.2].each do |delay|
      launch_oracle; ensure_session
      storage_case("S.3b read-only after #{delay} s") do |phase, d|
        if phase == :run
          t0 = Process.clock_gettime(Process::CLOCK_MONOTONIC)
          t = Thread.new { traverse(d) }
          sleep delay; File.chmod(0o500, d)
          t.value.merge('traverseSeconds' => (Process.clock_gettime(Process::CLOCK_MONOTONIC) - t0).round(2))
        else
          File.chmod(0o700, d) if phase == :restore
          nil
        end
      end
    end
    close(@session)
  ensure
    Dir[File.join(@root, '.local-work/qa666-runs', "maps-storage-*")].each { |d| File.chmod(0o700, d) rescue nil }
  end

  def map_copy(name)
    dst = File.join(@root, '.local-work/qa666-runs', "maps-storage-#{@tag}-#{name[0, 3]}-#{SecureRandom.hex(2)}")
    FileUtils.cp_r(@base_map, dst); FileUtils.rm_f(dst + '/route-execution.lock'); FileUtils.chmod_R('go-rwx', dst)
    dst
  end
end

if __FILE__ == $PROGRAM_NAME
  cli, sim, out = ARGV
  p = StorageProbe.new(cli, sim, out)
  p.instance_variable_set(:@base_map, ENV.fetch('QA666_MAP'))
  p.run(ARGV[3] ? [ARGV[3]] : ['storage'])
end
