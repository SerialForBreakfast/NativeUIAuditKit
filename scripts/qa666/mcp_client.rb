# QA666: minimal JSON-RPC client for TTR's `tvtestrig-mcp` stdio helper (1 persistent process).
# Used to compare the cost of 1 persistent connection with 1 aatv process per call.
require 'open3'
require 'json'
require 'timeout'

class TTRMCPClient
  attr_reader :stderr_lines

  def initialize(helper, project: nil, env: {})
    # MCP stdio mode takes no arguments; the project comes from TVTESTRIG_PROJECT.
    env = env.merge('TVTESTRIG_PROJECT' => project) if project
    @in, @out, @err, @wait = Open3.popen3(env, [helper, helper])
    @id = 0
    @stderr_lines = []
    @err_thread = Thread.new { @err.each_line { |l| @stderr_lines << l unless l.start_with?('[TVTR-') } rescue nil }
  end

  def request(method, params = {}, timeout: 45)
    @id += 1
    @in.puts(JSON.generate('jsonrpc' => '2.0', 'id' => @id, 'method' => method, 'params' => params))
    @in.flush
    Timeout.timeout(timeout) do
      loop do
        line = @out.gets or raise "MCP helper closed (exit #{@wait.value.exitstatus rescue '?'}): #{@stderr_lines.last(3).join}"
        msg = JSON.parse(line) rescue next
        return msg if msg['id'] == @id
      end
    end
  end

  def notify(method, params = {})
    @in.puts(JSON.generate('jsonrpc' => '2.0', 'method' => method, 'params' => params)); @in.flush
  end

  def start
    r = request('initialize', 'protocolVersion' => '2025-06-18', 'capabilities' => {},
                              'clientInfo' => { 'name' => 'qa666-probe', 'version' => '1' })
    notify('notifications/initialized')
    r
  end

  def tools
    request('tools/list').dig('result', 'tools') || []
  end

  def call(name, arguments = {}, timeout: 45)
    request('tools/call', { 'name' => name, 'arguments' => arguments }, timeout: timeout)
  end

  def close
    @in.close rescue nil
    Timeout.timeout(10) { @wait.value } rescue Process.kill('TERM', @wait.pid) rescue nil
  end
end
