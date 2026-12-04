#!/usr/bin/env ruby
# QA666 fake Fixture, changed answers (Joe, 2026-11-27: "Keep going").
# Replays the Fixture answers recorded by fake_fixture_probe.rb (run fake-3) from 127.0.0.1:8080, with 1 change per case.
# Only read-only commands run: fixture readiness and fixture scene. No remote session, no input.
# Usage: ruby fake_fixture2_probe.rb AATV PROJECT SIMULATOR_ID RECORDED_DIR NEW_RUN_DIR
require 'open3'
require 'json'
require 'socket'
require 'securerandom'
require 'timeout'

cli, root, sim, rec, out = ARGV
Dir.mkdir(out, 0o700)
BUNDLE = 'com.showblender.TVTestRigFixture'
REAL = {
  '/device' => File.read(File.join(rec, 'real_device.json')),
  '/scene' => File.read(File.join(rec, 'real_scene.json')),
  '/scene/metadata' => File.read(File.join(rec, 'real_scene_metadata.json')),
  '/state' => File.read(File.join(rec, 'real_state.json'))
}.freeze

def aatv(cli, root, *args)
  t0 = Process.clock_gettime(Process::CLOCK_MONOTONIC)
  o = e = ''; s = nil
  Timeout.timeout(90) { o, e, s = Open3.capture3([cli, cli], '--project', root, '--json', '--timeout-ms', '20000', *args) }
  v = JSON.parse(o) rescue nil
  d = v && v['data'].is_a?(Hash) ? (v['data'].values.first || {})['_0'] : nil
  { 'exit' => s.exitstatus, 'success' => v && v['success'], 'error' => v && v['error'] && v['error']['message'].to_s[0, 160], 'data' => d,
    'ms' => ((Process.clock_gettime(Process::CLOCK_MONOTONIC) - t0) * 1000).round, 'stderr' => v ? nil : e.lines.reject { |l| l.start_with?('[TVTR') }.last(2).join }
rescue Timeout::Error
  { 'exit' => nil, 'error' => 'client timeout 90 s' }
end

def view(r)
  d = r['data'] || {}
  { 'exit' => r['exit'], 'success' => r['success'], 'error' => r['error'], 'ms' => r['ms'], 'state' => d['state'], 'sceneState' => d['sceneState'],
    'identity' => d['identity'], 'canSendInput' => d['canSendInput'], 'focusedElementID' => d['focusedElementID'], 'isSettled' => d['isSettled'],
    'elementCount' => d['elementCount'], 'nextAction' => d['nextAction'].to_s[0, 160], 'stderr' => r['stderr'] }.reject { |_, x| x.nil? || x == '' }
end

# bodies: path => String, or a Proc(path) that returns a String; delay: seconds before reply; hang: never reply.
def serve(bodies, delay: 0, hang: false)
  served = []
  server = TCPServer.new('127.0.0.1', 8080)
  th = Thread.new do
    loop do
      c = server.accept
      Thread.new(c) do |s|
        line = s.gets.to_s; path = line.split[1].to_s.split('?').first
        while (h = s.gets) && h != "\r\n"; end
        served << path
        if hang
          sleep 60
        else
          sleep delay
          b = bodies[path]; b = b.call(path) if b.respond_to?(:call)
          if b
            s.write("HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nContent-Length: #{b.bytesize}\r\nConnection: close\r\n\r\n"); s.write(b)
          else
            s.write("HTTP/1.1 404 Not Found\r\nContent-Length: 0\r\nConnection: close\r\n\r\n")
          end
        end
        s.close
      rescue
        nil
      end
    end
  rescue IOError
    nil
  end
  [server, th, served]
end

rows = []
run_case = lambda do |name, bodies, **opt|
  server, th, served = serve(bodies, **opt)
  r = { 'readiness' => view(aatv(cli, root, 'fixture', 'readiness', '--simulator-udid', sim)), 'scene' => view(aatv(cli, root, 'fixture', 'scene')) }
  server.close; th.kill; th.join(2)
  r['served'] = served.group_by { |x| x }.transform_values(&:size)
  rows << { 'case' => name, 'value' => r }
  puts "#{name.ljust(46)} #{JSON.generate(r)[0, 600]}"; STDOUT.flush
end

scene = JSON.parse(REAL['/scene'])
meta = JSON.parse(REAL['/scene/metadata'])
dev = JSON.parse(REAL['/device'])
other = scene['elements'].find { |e| e['id'] != scene['activeFocusId'] && e['is_accessibility_element'] }['id']
refocus = lambda do |doc, ids|
  d = JSON.parse(JSON.generate(doc))
  d['activeFocusId'] = ids.first
  (d['elements'] || []).each { |e| e['is_focused'] = ids.include?(e['id']) }
  JSON.generate(d)
end

system('xcrun', 'simctl', 'terminate', sim, BUNDLE, out: File::NULL, err: File::NULL); sleep 2
rows << { 'case' => 'no Fixture', 'value' => view(aatv(cli, root, 'fixture', 'readiness', '--simulator-udid', sim)) }
puts "no Fixture readiness #{JSON.generate(rows.last['value'])[0, 300]}"

run_case.('F.0 control: unchanged replay', REAL)
run_case.("F.1 focus moved to #{other}", REAL.merge('/scene' => refocus.(scene, [other]), '/scene/metadata' => refocus.(meta, [other])))
run_case.('F.2 2 elements focused at once', REAL.merge('/scene' => refocus.(scene, [scene['activeFocusId'], other]), '/scene/metadata' => refocus.(meta, [meta['activeFocusId'], other])))
run_case.('F.3 scene JSON truncated', REAL.merge('/scene' => REAL['/scene'][0, 4000], '/scene/metadata' => REAL['/scene/metadata'][0, 4000]))
run_case.('F.4 scene with 64 MB padding field', REAL.merge('/scene' => JSON.generate(scene.merge('qaPad' => 'a' * 64 * 1024 * 1024)), '/scene/metadata' => JSON.generate(meta.merge('qaPad' => 'a' * 64 * 1024 * 1024))))
run_case.('F.5 device from another bundle', REAL.merge('/device' => JSON.generate(dev.merge('bundle_id' => 'com.example.notfixture'))))
run_case.('F.6 new fixture_run_id on every /device call', REAL.merge('/device' => ->(_) { JSON.generate(dev.merge('fixture_run_id' => SecureRandom.uuid.upcase)) }))
run_case.('F.7 device monotonic clock 1 day in the future', REAL.merge('/device' => JSON.generate(dev.merge('monotonic_nanoseconds' => dev['monotonic_nanoseconds'] + 86_400 * 10**9))))
run_case.('F.8 every answer delayed 25 s', REAL, delay: 25)
run_case.('F.9 server accepts and never replies', REAL, hang: true)
File.write(File.join(out, 'fake2.jsonl'), rows.map { |r| JSON.generate(r) }.join("\n") + "\n")
