#!/usr/bin/env ruby
# QA666 intent label matching (Joe, 2026-11-27: "Keep trying new qa").
# Uses `intent resolve` only (no input). Needs Fixture 5e30466b and a reader every 0.3 s (IN1 workaround).
# Usage: QA666_TTR_ROOT=TTR QA666_QUALIFIED_MAP=DIR ruby label_probe.rb AATV SIMULATOR_ID NEW_RUN_DIR
require_relative 'in1_gap_probe'

class LabelProbe < GapProbe
  def resolve(req)
    raw, err, st = Open3.capture3([@cli, @cli], '--project', @root, '--json', 'intent', 'resolve', '--request-json', JSON.generate(req))
    v = JSON.parse(raw) rescue { 'raw' => raw[0, 200], 'stderr' => err.lines.reject { |l| l.start_with?('[TVTR') }.last(2).join }
    t = v.dig('data', 'agentControl', '_0') || {}
    { 'exit' => st.exitstatus, 'success' => v['success'], 'state' => t['state'], 'reason' => t['reason'] || (v['error'] || {})['message'],
      'resolvedLabel' => t.dig('resolution', 'publicLabel') }
  end

  def run_labels
    qualified = ENV.fetch('QA666_QUALIFIED_MAP')
    system('xcrun', 'simctl', 'terminate', @sim, @bundle, out: File::NULL, err: File::NULL); @launched = false
    restart(['--fixture-northstar', '--fixture-sdk-layout'], nil) { a = (get('/diagnostics/sdk') rescue nil); a if a && a['runID'] == @run }
    start_poller
    connect
    wait_for(20) { (f = snap) && f['currentFocusID'] == WATCH } rescue nil
    target = structured_target
    press('right'); focused = snap
    dir = File.join(@out, 'map'); bind_watchlist(dir, qualified, target, focused)
    label = control_row(focused)['publicLabel']
    labels = { 'exact' => label, 'word only' => 'Watchlist', 'ASCII plus' => label.sub('＋', '+'), '1 space' => label.sub(/\s+/, ' '),
               'lower case' => label.downcase, 'zero-width space inside' => label.sub('Watch', "Watch​"),
               'trailing space' => label + ' ', 'Cyrillic a homoglyph' => label.sub('a', "а"),
               'NBSP for spaces' => label.gsub(' ', " "), 'empty' => '', '257 bytes' => 'x' * 257, 'other control label' => 'Watch now' }
    rows = []
    labels.each do |name, l|
      f = snap
      req = { operation: 'activate_once', simulatorID: @sim, sessionID: @session, mapDirectory: dir, recipeID: WATCHLIST_RECIPE, enrollmentFile: @enroll,
              origin: 'http://127.0.0.1:8080', processID: f.fetch('processID'), runID: @run, observationRevision: f.fetch('control').fetch('revision'),
              publicLabel: l, postconditionStateID: checkpoint(true), maxInputs: 1, timeoutMS: 30_000 }
      r = resolve(req).merge('case' => name, 'label' => l.inspect[0, 60], 'labelBytes' => l.bytesize)
      rows << r
      puts format('%-26s %-30s -> exit %-3s %-9s %s', name, l.inspect[0, 30], r['exit'], r['state'].inspect, r['reason'].to_s[0, 90]); STDOUT.flush
    end
    rows << { 'case' => 'ledger after resolves', 'activations' => ledger['activations'].size }
    puts "ledger activations after resolves: #{rows.last['activations']}"
    File.write(@out + '/labels.jsonl', rows.map { |x| JSON.generate(x) }.join("\n") + "\n")
  ensure
    stop_poller; disconnect
  end
end

if __FILE__ == $PROGRAM_NAME
  cli, sim, out = ARGV
  p = LabelProbe.new(cli, sim, out)
  begin
    p.run_labels
  ensure
    system('xcrun', 'simctl', 'terminate', sim, 'com.showblender.TVTestRigFixture', out: File::NULL, err: File::NULL)
    FileUtils.rm_f(Dir[File.join(out, 'enroll-*.json')])
  end
end
