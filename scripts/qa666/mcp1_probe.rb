#!/usr/bin/env ruby
# QA666 MCP1 in depth (Joe, 2026-11-27: "Keep testing").
# Sends JSON-RPC lines of several sizes to tvtestrig-mcp and records every stdout line (id included), not only the matching id.
# Read-only tools only (agent.capabilities). No device action.
# Usage: ruby mcp1_probe.rb MCP_HELPER PROJECT OUT_JSONL
require 'open3'
require 'json'
require 'timeout'

helper, project, out = ARGV
i, o, e, w = Open3.popen3({ 'TVTESTRIG_PROJECT' => project }, [helper, helper])
Thread.new { e.each_line { } rescue nil }
lines = Queue.new
Thread.new { o.each_line { |l| lines << l } rescue nil }
id = 0
send = lambda do |obj_or_raw|
  s = obj_or_raw.is_a?(String) ? obj_or_raw : JSON.generate(obj_or_raw)
  i.write(s + "\n"); i.flush; s.bytesize
end
collect = lambda do |secs|
  got = []; deadline = Time.now + secs
  loop do
    left = deadline - Time.now; break if left <= 0
    begin
      got << Timeout.timeout(left) { lines.pop }
    rescue Timeout::Error
      break
    end
  end
  got.map { |l| j = (JSON.parse(l) rescue nil); j.is_a?(Array) ? { 'batch' => j.map { |x| { 'id' => x['id'], 'error' => x['error'] && x['error']['message'], 'hasResult' => x.key?('result') } } } : j ? { 'id' => j['id'], 'error' => j['error'], 'hasResult' => j.key?('result'), 'bytes' => l.bytesize } : { 'raw' => l[0, 200] } }
end
rows = []
log = ->(name, bytes, got) { rows << { 'case' => name, 'requestBytes' => bytes, 'replies' => got }; puts format('%-44s %8s B -> %s', name, bytes, JSON.generate(got)[0, 230]); STDOUT.flush }

log.('initialize', send.({ jsonrpc: '2.0', id: (id += 1), method: 'initialize', params: { protocolVersion: '2025-06-18', capabilities: {}, clientInfo: { name: 'qa666-mcp1', version: '1' } } }), collect.(5))
send.({ jsonrpc: '2.0', method: 'notifications/initialized' })
call = ->(pad) { { jsonrpc: '2.0', id: (id += 1), method: 'tools/call', params: { name: 'agent.capabilities', arguments: { id: 'qa' + 'x' * pad } } } }
base = JSON.generate(call.(0)).bytesize
# Binary search for the largest line the coordinator accepts (answer has a result, not requestTooLarge).
lo, hi = 1_000, 65_536 - base
while lo < hi
  mid = (lo + hi + 1) / 2
  send.(call.(mid)); g = collect.(10)
  ok = g.any? { |x| x['hasResult'] } || g.none? { |x| (x['error'] || {})['data'].to_s.include?('requestTooLarge') }
  ok ? lo = mid : hi = mid - 1
end
log.("largest accepted: #{base + lo} B", base + lo, [])
[65_536 - base - 2, 65_536 - base - 1, 65_536 - base, 65_536 - base + 1, 70_000, 1_100_000].each do |pad|
  req = call.(pad)
  log.("tools/call padded to #{JSON.generate(req).bytesize} B (id #{id})", send.(req), collect.(15))
end
log.('ping after oversize', send.({ jsonrpc: '2.0', id: (id += 1), method: 'ping' }), collect.(5))
log.('oversize notification (no id)', send.({ jsonrpc: '2.0', method: 'notifications/qa', params: { x: 'y' * 70_000 } }), collect.(5))
log.('oversize batch of 2', send.([{ jsonrpc: '2.0', id: (id += 1), method: 'ping' }, { jsonrpc: '2.0', id: (id += 1), method: 'tools/call', params: { name: 'agent.capabilities', arguments: { id: 'z' * 70_000 } } }]), collect.(10))
log.('batch of 2 small pings', send.([{ jsonrpc: '2.0', id: (id += 1), method: 'ping' }, { jsonrpc: '2.0', id: (id += 1), method: 'ping' }]), collect.(5))
log.('invalid JSON line', send.('{"jsonrpc":"2.0","id":' + (id += 1).to_s + ',"method":'), collect.(5))
log.('ping at end', send.({ jsonrpc: '2.0', id: (id += 1), method: 'ping' }), collect.(5))
i.close; status = (Timeout.timeout(10) { w.value } rescue nil)
rows << { 'case' => 'exit', 'status' => status&.exitstatus }
File.write(out, rows.map { |r| JSON.generate(r) }.join("\n") + "\n")
puts "helper exit #{status&.exitstatus.inspect}"
