#!/usr/bin/env ruby
# QA666 fake Fixture (Joe, 2026-11-27: "Keep trying new qa").
# The legacy Fixture route path reads /device and /scene over loopback HTTP with no authentication.
# This probe records real answers from the oracle scene, stops the Fixture, and replays them from a local server on
# 127.0.0.1:8080. Only read-only commands run against the fake: fixture readiness, fixture scene, sdk snapshot.
# No remote session, no input.
# Usage: ruby fake_fixture_probe.rb AATV PROJECT SIMULATOR_ID NEW_RUN_DIR
require 'open3'
require 'json'
require 'socket'
require 'net/http'
require 'securerandom'
require 'fileutils'

cli, root, sim, out = ARGV
Dir.mkdir(out, 0o700)
BUNDLE = 'com.showblender.TVTestRigFixture'
PATHS = %w[/device /scene /scene/metadata /state /].freeze

def aatv(cli, root, *args)
  o, e, s = Open3.capture3([cli, cli], '--project', root, '--json', '--timeout-ms', '20000', *args)
  v = JSON.parse(o) rescue nil
  d = v && v['data'].is_a?(Hash) ? (v['data'].values.first || {})['_0'] : nil
  { 'exit' => s.exitstatus, 'success' => v && v['success'], 'error' => v && v['error'], 'data' => d,
    'stderr' => v ? nil : e.lines.reject { |l| l.start_with?('[TVTR') }.last(2).join }
end

def get(path)
  h = Net::HTTP.new('127.0.0.1', 8080); h.open_timeout = 2; h.read_timeout = 4; h.max_retries = 0
  r = h.get(path); [r.code.to_i, r.body]
rescue => e
  [0, e.class.to_s]
end

def summary(r)
  d = r['data'] || {}
  { 'exit' => r['exit'], 'success' => r['success'], 'error' => r['error'] && r['error']['message'].to_s[0, 160],
    'keys' => d.keys.first(12), 'ready' => d['ready'] || d['state'] || d['status'], 'focus' => d['focusedID'] || d['focus'] || d.dig('observationDiagnostics', 'observedID'),
    'udid' => d['simulator_udid'] || d.dig('device', 'simulator_udid'), 'stderr' => r['stderr'],
    'canSendInput' => d['canSendInput'], 'foreground' => d['foreground'], 'sceneState' => d['sceneState'], 'endpointAvailable' => d['endpointAvailable'],
    'controlReadiness' => d['controlReadiness'], 'identity' => d['identity'], 'nextAction' => d['nextAction'].to_s[0, 200], 'sources' => d['sources'],
    'focusedElementID' => d['focusedElementID'], 'isSettled' => d['isSettled'], 'elementCount' => d['elementCount'], 'sdkState' => d['state'], 'fresh' => d['fresh'],
    'issues' => (d['issues'] || []).map { |i| i.is_a?(Hash) ? i['code'] : i }.first(6) }
end

rows = []
log = ->(name, v) { rows << { 'case' => name, 'value' => v }; puts "#{name.ljust(44)} #{JSON.generate(v.is_a?(Hash) ? v.reject { |k, x| x.nil? || k == 'keys' } : v)[0, 700]}"; STDOUT.flush }

system('xcrun', 'simctl', 'terminate', sim, BUNDLE, out: File::NULL, err: File::NULL)
l = aatv(cli, root, 'fixture', 'launch', '--simulator-udid', sim, '--scene', 'oracle')
l = aatv(cli, root, 'fixture', 'launch', '--simulator-udid', sim, '--scene', 'oracle') unless l['success']
log.('launch oracle', summary(l)); sleep 3
captured = PATHS.to_h { |p| [p, get(p)] }
captured.each { |p, (c, b)| File.write(File.join(out, "real#{p.tr('/', '_')}.json"), b.to_s) if c == 200 }
log.('captured paths', captured.transform_values { |c, b| [c, b.to_s.bytesize] })
real = { 'readiness' => summary(aatv(cli, root, 'fixture', 'readiness', '--simulator-udid', sim)), 'scene' => summary(aatv(cli, root, 'fixture', 'scene')) }
log.('REAL fixture readiness', real['readiness']); log.('REAL fixture scene', real['scene'])

system('xcrun', 'simctl', 'terminate', sim, BUNDLE, out: File::NULL, err: File::NULL); sleep 2
log.('port 8080 after terminate', get('/device').first)
log.('no Fixture: fixture readiness', summary(aatv(cli, root, 'fixture', 'readiness', '--simulator-udid', sim)))

served = []
start_fake = lambda do |bodies|
  server = TCPServer.new('127.0.0.1', 8080)
  th = Thread.new do
    loop do
      c = server.accept
      Thread.new(c) do |s|
        line = s.gets.to_s; path = line.split[1].to_s.split('?').first; method = line.split[0]
        while (h = s.gets) && h != "\r\n"; end
        served << "#{method} #{path}"
        body = bodies[path]
        if body
          s.write("HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nContent-Length: #{body.bytesize}\r\nConnection: close\r\n\r\n#{body}")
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
  [server, th]
end
bodies = captured.select { |_, (c, _)| c == 200 }.transform_values { |_, b| b }

server, th = start_fake.(bodies)
fake = { 'readiness' => summary(aatv(cli, root, 'fixture', 'readiness', '--simulator-udid', sim)), 'scene' => summary(aatv(cli, root, 'fixture', 'scene')) }
log.('FAKE fixture readiness', fake['readiness']); log.('FAKE fixture scene', fake['scene'])
enroll = File.join(out, 'enroll-fake.json')
File.write(enroll, JSON.generate('appID' => BUNDLE, 'processID' => SecureRandom.uuid.upcase, 'runID' => SecureRandom.uuid.upcase, 'secretBase64' => [SecureRandom.random_bytes(32)].pack('m0')))
File.chmod(0o600, enroll)
log.('FAKE sdk snapshot (control: must refuse)', summary(aatv(cli, root, 'sdk', 'snapshot', '--endpoint', 'http://127.0.0.1:8080/diagnostics/sdk/probe', '--enrollment', enroll)))
sleep 60
log.('FAKE fixture readiness after 60 s replay', summary(aatv(cli, root, 'fixture', 'readiness', '--simulator-udid', sim)))
server.close; th.join(2)

dev = JSON.parse(bodies['/device']) rescue {}
other = bodies.merge('/device' => JSON.generate(dev.merge('simulator_udid' => SecureRandom.uuid.upcase)))
server, th = start_fake.(other)
log.('FAKE with other simulator_udid: readiness', summary(aatv(cli, root, 'fixture', 'readiness', '--simulator-udid', sim)))
server.close; th.join(2)
FileUtils.rm_f(enroll)
log.('requests served by fake', served.group_by { |x| x }.transform_values(&:size))
File.write(File.join(out, 'fake.jsonl'), rows.map { |r| JSON.generate(r) }.join("\n") + "\n")
