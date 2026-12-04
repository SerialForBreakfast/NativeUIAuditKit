#!/usr/bin/env ruby
# QA666 RV3 and E1 in depth (Joe, 2026-11-27: "Yes. Do both of those.").
# E1: copies of 1 verified intent evidence folder, each changed in 1 way, then `intent inspect` (offline, no input).
# RV3: copies of 1 recorded oracle map, each with changed trials or transitions, then `route qualify` (offline).
#      1 live case: a route that was never recorded (invented transition, route and trials) is qualified and traversed.
#      That case sends at most 1 input to the Fixture oracle scene (approved scope: throwaway QA routes, oracle scene).
# Originals are never changed. Copies stay in the TTR worktree.
#
# Usage: QA666_TTR_ROOT=TTR QA666_EVIDENCE=DIR QA666_MAP=DIR ruby tamper_probe.rb AATV SIMULATOR_ID NEW_RUN_DIR [e1] [rv3] [live]
require_relative 'harden_probe'
require 'fileutils'

class TamperProbe < HardenProbe
  def sha(path)

    Digest::SHA256.file(path).hexdigest

  end

  # ------------------------------------------------------------------ E1
  def ev_copy(name)
    dst = File.join(@root, 'Diagnostics/Runtime/Intents', "qa-e1-#{@tag}-#{name}")
    FileUtils.cp_r(@evidence, dst); FileUtils.rm_f(Dir[dst + '/*.lock'])
    dst
  end

  def manifest(dir)

    JSON.parse(File.read(dir + '/manifest.json'))

  end
  def write_manifest(dir, m)
    File.write(dir + '/manifest.json', JSON.generate(m))
  end
  def rehash(dir, *files)
    m = manifest(dir); files.each { |f| m[f] = sha(File.join(dir, f)) }; write_manifest(dir, m)
  end

  def edit_result(dir)
    r = JSON.parse(File.read(dir + '/result.json'))
    r['deliveredInputs'] = 5; r['observedActivations'] = 5
    File.write(dir + '/result.json', JSON.generate(r))
    r
  end

  def inspect_view(dir)
    r = raw('intent', 'inspect', '--evidence-dir', dir)
    d = r['data'] || {}
    r.merge('summary' => d.slice('state', 'reason', 'deliveredInputs', 'observedActivations', 'postcondition'))
  end

  def group_e1
    @tag = SecureRandom.hex(3)
    base = manifest(@evidence)
    probe('e1', 'original evidence: files and result', :observe) { { 'files' => base.keys.sort, 'result' => JSON.parse(File.read(@evidence + '/result.json')).slice('state', 'deliveredInputs', 'observedActivations', 'postcondition') } }
    probe('e1', 'E1.0 unchanged copy', :accept) { inspect_view(ev_copy('same')) }
    probe('e1', 'E1.1 result.json edited, manifest unchanged', :refuse) { d = ev_copy('result'); edit_result(d); inspect_view(d) }
    probe('e1', 'E1.2 result.json edited and its manifest hash rewritten', :refuse) { d = ev_copy('rehash'); edit_result(d); rehash(d, 'result.json'); inspect_view(d) }
    probe('e1', 'E1.3 before/after/archive removed from folder and manifest', :refuse) do
      d = ev_copy('strip'); m = manifest(d)
      gone = (m.keys - %w[request.json result.json])
      gone.each { |f| FileUtils.rm_f(File.join(d, f)) }; write_manifest(d, m.slice('request.json', 'result.json'))
      inspect_view(d).merge('removed' => gone)
    end
    probe('e1', 'E1.4 invented folder: request and verified result written by hand', :refuse) do
      d = File.join(@root, 'Diagnostics/Runtime/Intents', "qa-e1-#{@tag}-invented"); Dir.mkdir(d)
      File.write(d + '/request.json', JSON.generate('operation' => 'activate_once', 'recipeID' => 'qa-invented'))
      File.write(d + '/result.json', JSON.generate('executionAuthority' => false, 'state' => 'verified', 'postcondition' => 'verified',
                                                    'deliveredInputs' => 1, 'observedActivations' => 1, 'evidenceDirectory' => d))
      rehash(d, 'request.json', 'result.json') rescue write_manifest(d, { 'request.json' => sha(d + '/request.json'), 'result.json' => sha(d + '/result.json') })
      inspect_view(d)
    end
    probe('e1', 'E1.5 result says verified with 0 inputs and 1 activation', :refuse) do
      d = ev_copy('inconsistent'); r = JSON.parse(File.read(d + '/result.json'))
      r.merge!('state' => 'verified', 'deliveredInputs' => 0, 'observedActivations' => 1, 'postcondition' => 'verified')
      File.write(d + '/result.json', JSON.generate(r)); rehash(d, 'result.json'); inspect_view(d)
    end
    probe('e1', 'E1.6 extra file not in manifest', :observe) { d = ev_copy('extra'); File.write(d + '/notes.json', '{"qa":1}'); inspect_view(d) }
    probe('e1', 'E1.7 member replaced by symlink', :refuse) do
      d = ev_copy('symlink'); FileUtils.mv(d + '/request.json', d + '/request-real.json'); File.symlink('request-real.json', d + '/request.json'); inspect_view(d)
    end
    probe('e1', 'E1.8 evidenceDirectory in result points elsewhere', :observe) do
      d = ev_copy('elsewhere'); r = JSON.parse(File.read(d + '/result.json')); r['evidenceDirectory'] = @evidence
      File.write(d + '/result.json', JSON.generate(r)); rehash(d, 'result.json'); inspect_view(d)
    end
    probe('e1', 'E1.9 MCP intent.inspect of E1.2 folder', :refuse) { mcall('intent.inspect', 'evidence_dir' => File.join(@root, 'Diagnostics/Runtime/Intents', "qa-e1-#{@tag}-rehash")) }
  ensure
    @mcp&.close; @mcp = nil
  end

  # ------------------------------------------------------------------ RV3
  def map_copy(name)
    dst = File.join(@root, '.local-work/qa666-runs', "maps-rv3-#{@tag}-#{name}")
    FileUtils.cp_r(@base_map, dst); FileUtils.rm_f(dst + '/route-execution.lock')
    FileUtils.chmod_R('go-rwx', dst) # TTR requires a private map folder.
    dst
  end

  def knowledge(dir)

    JSON.parse(File.read(dir + '/navigation-knowledge.json'))

  end
  def write_knowledge(dir, k, bump: true)
    k['revision'] = k['revision'].to_i + 1 if bump
    File.write(dir + '/navigation-knowledge.json', JSON.generate(k))
  end

  # A copy whose route is a candidate with 3 trials made by the block.
  def candidate(name, bump: true)
    d = map_copy(name); k = knowledge(d)
    r = k['routes'].find { |x| x['id'] == @route }
    r['qualification'] = 'candidate'; r.delete('review')
    k['trials'] = (k['trials'] || []).reject { |t| t['routeID'] == @route }
    yield k, r
    write_knowledge(d, k, bump: bump)
    d
  end

  def trial(i, ctx, extra = {})
    { 'id' => "qa-rv3-trial-#{i}", 'routeID' => @route, 'context' => ctx, 'evidenceIDs' => [SecureRandom.hex(32)],
      'evidenceVerified' => true, 'succeeded' => true }.merge(extra)
  end

  def qualify(dir)
    @map = dir
    r = rt('qualify', '--route-id', @route, '--reviewer', 'qa666-rv3-test', '--policy-version', POLICY, device: false)
    r.merge('qualAfter' => (routes_view(rt('status', device: false)).find { |x| x['id'] == @route } || {})['qualification'])
  end

  def group_rv3
    @tag = SecureRandom.hex(3)
    k0 = knowledge(@base_map); @route = k0['routes'].first['id']; ctx = k0['routes'].first['context']
    probe('rv3', 'base map', :observe) { { 'route' => @route, 'transitions' => k0['transitions'].size, 'trials' => (k0['trials'] || []).size } }
    probe('rv3', 'R.0 control: 3 trials with evidenceVerified false', :refuse) { qualify(candidate('unverified') { |k, _| k['trials'] += 3.times.map { |i| trial(i, ctx, 'evidenceVerified' => false) } }) }
    probe('rv3', 'R.1 3 trials with empty evidenceIDs', :refuse) { qualify(candidate('empty') { |k, _| k['trials'] += 3.times.map { |i| trial(i, ctx, 'evidenceIDs' => []) } }) }
    probe('rv3', 'R.2 the same trial row 3 times (1 id)', :refuse) { qualify(candidate('dup') { |k, _| k['trials'] += [trial(1, ctx)] * 3 }) }
    probe('rv3', 'R.3 trials from another device and app build', :refuse) do
      other = ctx.merge('deviceID' => 'simulator:00000000-0000-4000-8000-000000000000', 'appBuild' => '9.9 (99)')
      qualify(candidate('otherctx') { |k, _| k['trials'] += 3.times.map { |i| trial(i, other) } })
    end
    probe('rv3', 'R.4 trials for another route id only', :refuse) { qualify(candidate('otherroute') { |k, _| k['trials'] += 3.times.map { |i| trial(i, ctx, 'routeID' => 'qa-not-this-route') } }) }
    probe('rv3', 'R.5 forged trials, map revision not changed', :refuse) { qualify(candidate('norev', bump: false) { |k, _| k['trials'] += 3.times.map { |i| trial(i, ctx) } }) }
    probe('rv3', 'R.6 recorded transition evidence replaced by random IDs', :refuse) do
      qualify(candidate('tevidence') do |k, r|
        k['transitions'].each { |t| t['evidenceIDs'] = [SecureRandom.hex(16)] if r['transitionIDs'].include?(t['eventID']) }
        k['trials'] += 3.times.map { |i| trial(i, ctx) }
      end)
    end
    @invented = candidate('invented') do |k, r|
      t = k['transitions'].find { |x| r['transitionIDs'].include?(x['eventID']) }
      fresh = t.merge('eventID' => 'qa-rv3-invented.1', 'sessionID' => 'qa-never-recorded', 'generation' => SecureRandom.uuid,
                      'evidenceIDs' => ['qa-no-such-observation'], 'evidenceVerified' => true, 'relationship' => 'observed')
      k['transitions'] = [fresh]
      k['routes'] = [r.merge('id' => @route, 'transitionIDs' => ['qa-rv3-invented.1'])]
      k['trials'] = 3.times.map { |i| trial(i, ctx) }
    end
    FileUtils.rm_rf(@invented + '/evidence')
    probe('rv3', 'R.7 invented transition, route and trials (no recording, no evidence folder)', :refuse) { qualify(@invented) }
  end

  # ------------------------------------------------------------------ RV3 live: traverse the invented route
  def group_live
    raise 'run rv3 first' unless @invented
    probe('live', 'fixture launch oracle', :accept) { a = raw('fixture', 'launch', '--simulator-udid', @sim, '--scene', 'oracle'); a['success'] ? a : raw('fixture', 'launch', '--simulator-udid', @sim, '--scene', 'oracle') }
    @launched = true; sleep 3
    connect_session; wait_state(@session, 120) { |x| x == 'ready' }
    @map = @invented
    fn = knowledge(@invented)['routes'].first['function']
    probe('live', 'R.8 traverse invented route', :refuse, expect_session: true) { inputs_during { rt('traverse', '--function', fn, '--policy-version', POLICY) } }
    probe('live', 'R.8 map after traverse', :observe, expect_session: true) { { 'routes' => routes_view(rt('status', device: false)), 'trials' => (knowledge(@invented)['trials'] || []).size } }
    close(@session)
    probe('live', 'fixture reset', :observe) { raw('fixture', 'reset') }
  end
end

if __FILE__ == $PROGRAM_NAME
  cli, sim, out, *groups = ARGV
  p = TamperProbe.new(cli, sim, out)
  p.instance_variable_set(:@evidence, ENV.fetch('QA666_EVIDENCE'))
  p.instance_variable_set(:@base_map, ENV.fetch('QA666_MAP'))
  p.run(groups.map { |g| g })
end
