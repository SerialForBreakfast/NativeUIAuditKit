# Offline test of the QA666 multi-turn loop. TTR IO (restart, sample, screenshot, presses) is stubbed.
# Usage: QA666_TTR_ROOT=/path/to/TVTestRig-worktree ruby scripts/qa666/test_turn_episode.rb
require 'minitest/autorun'
require 'minitest/mock'
require 'tmpdir'
require_relative 'run_local_pair'

class FakeProvider
  attr_reader :prompts, :images, :unknown
  def initialize(actions); @actions = actions; @prompts = []; @images = []; @unknown = false; end
  def ask(_dir, prompt, image = nil); @prompts << prompt; @images << image; { 'action' => @actions.shift }; end
end

class FakeChecker
  attr_reader :prompts, :unknown
  def initialize(answers); @answers = answers; @prompts = []; @unknown = false; end
  def ask(_dir, prompt, _image = nil)
    @prompts << prompt
    a = @answers.shift
    raise JSON::ParserError, "unexpected token at ''" if a == :empty
    { 'complete' => a }
  end
end

class FakeConfirmer
  attr_reader :prompts, :unknown
  def initialize(answers); @answers = answers; @prompts = []; @unknown = false; end
  def ask(_dir, prompt, _image = nil); @prompts << prompt; { 'remaining' => @answers.shift }; end
end

class TurnEpisodeTest < Minitest::Test
  def run_episode(actions, arm: 'image960', max_turns: 5, checker: nil, confirmer: nil)
    t = LocalTurnRun.allocate
    pressed = []
    Dir.mktmpdir(nil, File.expand_path('../../.build', __dir__)) do |out|
      t.instance_variable_set(:@out, out); t.instance_variable_set(:@run, 'r')
      t.instance_variable_set(:@max_turns, max_turns); t.instance_variable_set(:@provider, FakeProvider.new(actions))
      t.instance_variable_set(:@checker, checker)
      t.instance_variable_set(:@confirmer, confirmer)
      t.define_singleton_method(:restart) { |*_| nil }
      t.define_singleton_method(:survey) { |_| raise 'survey must not run' if arm == 'image960' }
      t.define_singleton_method(:sample) { { 'runID' => 'r' } }
      t.define_singleton_method(:snap) { {} }
      t.define_singleton_method(:screenshot) { |dir, _| File.join(dir, 's.png') }
      t.define_singleton_method(:content) { |*a| [nil, { 'path' => File.join(a[4], 's.jpg') }] }
      t.define_singleton_method(:persist) { nil }
      t.define_singleton_method(:execute_button) { |b| pressed << b }
      MatchedFixtureBenchmark.stub(:signature, 'same') { t.turn_episode('walks-scroll-homeward', arm, 'Find Homeward.', slot: 's') }
    end
    puts t.instance_variable_get(:@issue) if ENV["DEBUG"]
    [t, pressed]
  end

  def test_stops_on_done_and_sends_history
    t, pressed = run_episode(%w[down down done])
    assert_equal %w[down down], pressed
    assert_equal 'done', t.instance_variable_get(:@decision)
    p = t.instance_variable_get(:@provider)
    assert_equal 3, p.prompts.size
    assert_includes p.prompts.last, 'oldest first: down, down.'
    assert p.images.all? { |i| i.end_with?('s.jpg') }
  end

  def test_turn_limit_is_an_issue_not_success
    t, pressed = run_episode(%w[down down down], max_turns: 3)
    assert_equal 3, pressed.size
    assert_nil t.instance_variable_get(:@decision)
    assert_match(/turn limit/, t.instance_variable_get(:@issue))
  end

  def test_abstain_sends_no_input
    t, pressed = run_episode(%w[abstain])
    assert_empty pressed
    assert_equal 'abstain', t.instance_variable_get(:@decision)
  end

  def test_instruction_has_no_home_and_lists_actions
    text = LocalTurnRun.turn_instruction('Do X.', [], nil)
    assert_includes text, 'up|down|left|right|select|back|done|abstain'
    refute_includes text, 'home'
    assert_includes text, 'oldest first: none.'
  end

  def test_completion_check_yes_ends_with_done_without_action_call
    c = FakeChecker.new([false, true])
    t, pressed = run_episode(%w[select select right], checker: c)
    assert_equal %w[select select], pressed
    assert_equal 'done', t.instance_variable_get(:@decision)
    assert_equal 2, t.instance_variable_get(:@provider).prompts.size
    assert_equal 2, c.prompts.size # No check before the first button.
    assert_includes c.prompts.last, 'oldest first: select, select.'
    refute_includes c.prompts.last, 'home'
  end

  def test_empty_check_reply_is_unconfirmed_and_the_episode_continues
    c = FakeChecker.new([:empty, false])
    t, pressed = run_episode(%w[select select done], checker: c)
    assert_equal %w[select select], pressed
    assert_equal 'done', t.instance_variable_get(:@decision)
    assert_equal ['unconfirmed', false], t.instance_variable_get(:@checks).map { |x| x['complete'] }
  end

  def test_disagreeing_confirmation_continues_and_agreement_ends
    c = FakeChecker.new([true, true])
    k = FakeConfirmer.new([true, false])
    t, pressed = run_episode(%w[up right select], checker: c, confirmer: k)
    assert_equal %w[up right], pressed # Yes after up is rejected by the reversed question; yes after right agrees.
    assert_equal 'done', t.instance_variable_get(:@decision)
    assert_equal [false, true], t.instance_variable_get(:@checks).map { |x| x['agreed'] }
    assert_includes k.prompts.first, 'still not done'
    refute_includes k.prompts.first, 'home'
  end

  def test_progress_rule_is_off_by_default_and_precedes_history
    refute_includes LocalTurnRun.turn_instruction('Do X.', %w[select], nil), 'Progress rule'
    text = LocalTurnRun.turn_instruction('Do X.', %w[select], nil, progress_rule: true)
    assert_operator text.index('Progress rule'), :<, text.index('oldest first: select.')
    refute_includes text, 'home'
  end
end

# TTR a356aace rejects `remote status` while a session starts. The wrapper repeats the status read,
# sends connect and disconnect once each, and does not disconnect while the session is starting.
class RemoteSessionTest < Minitest::Test
  def session_run(states)
    t = LocalTurnRun.allocate
    sent = []
    t.instance_variable_set(:@sim, 'SIM')
    t.define_singleton_method(:sleep) { |_| nil }
    t.define_singleton_method(:command) do |*args|
      args == ['status'] ? { 'queuedCommandCount' => 0 } : { 'can_run' => true, 'ownership' => [{ 'state' => 'clear' }] }
    end
    t.define_singleton_method(:remote) do |action, *_|
      sent << action
      next { 'operationID' => 'OP' } unless action == 'status'
      s = states.shift or raise 'no more states'
      raise "simulator remote status: {\"code\"=>\"commandRejected\"}" if s == :rejected
      { 'state' => s }
    end
    [t, sent]
  end

  def test_rejected_status_while_starting_is_repeated
    t, sent = session_run([:rejected, 'starting', 'ready', 'ready', 'stopping', 'closed'])
    ran = false
    t.with_remote_session { ran = true }
    assert ran
    assert_equal 1, sent.count('connect')
    assert_equal 1, sent.count('disconnect')
    assert_nil t.instance_variable_get(:@session)
  end

  def test_episode_error_is_kept_and_session_closed
    t, sent = session_run([:rejected, 'starting', 'starting', 'ready', 'ready', 'closed'])
    e = assert_raises(RuntimeError) { t.with_remote_session { raise 'episode failed' } }
    assert_equal 'episode failed', e.message
    assert_equal %w[connect status status status status status disconnect status], sent
  end

  def test_other_status_errors_still_raise
    t, = session_run([])
    t.define_singleton_method(:remote) { |*_| raise 'simulator remote status: {"code"=>"serviceUnavailable"}' }
    assert_raises(RuntimeError) { t.remote_state }
  end
end
