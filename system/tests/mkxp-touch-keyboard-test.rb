# The datagram bridge presents text and edit/confirm keys through the same
# Input methods used by the original Window_TextEntry_Keyboard classes.
require 'socket'
module Input
  KEY_RETURN=40
  KEY_BACKSPACE=42
  class << self
    attr_accessor :text_input
    def gets; @physical || ''; end
    def physically_type(text); @physical=text; end
    def update; :updated; end
    def triggerex?(key); key==:F1; end
    def repeatex?(_); false; end
  end
end
if ENV['BANANA_TEST_MKXP_INHERITED']
  out=nil
  # The headless UI sender has already handled real touch coordinates.
else
  input,out = Socket.pair(Socket::AF_UNIX,Socket::SOCK_DGRAM,0)
  ENV['BANANA_MKXP_TEXT_FD']=input.fileno.to_s
end
require_relative '../rpg/mkxp/banana-script-compat'
raise 'keyboard bridge not installed' unless Input.respond_to?(:banana_panel_poll_text)
def check(ok); raise 'MKXP keyboard assertion failed' unless ok; end
Input.text_input=true
if out
  out.send("Ta",0)
  out.send("T한",0)
  out.send("R글",0)
  out.send("B",0)
end
check(Input.update==:updated)
check(Input.triggerex?(:F1))
check(!Input.triggerex?(Input::KEY_RETURN))
# Actual game editors use Input.gets.each_char and insert each Unicode letter.
name=''
Input.gets.each_char { |c| name<<c }
check(name=='a한글')
check(Input.gets.empty?)
Input.update
check(Input.triggerex?(Input::KEY_RETURN))
check(!Input.triggerex?(Input::KEY_BACKSPACE))
Input.update
check(Input.repeatex?(:BACKSPACE))
Input.update
check(!Input.triggerex?(Input::KEY_BACKSPACE))
if out
  # Ignore packets while no text field is open, including a stray Enter.
  Input.text_input=false
  out.send('Rx',0)
  Input.update
  check(Input.gets.empty? && !Input.triggerex?(:RETURN))
  Input.text_input=true
  Input.physically_type('z')
  out.send('T한',0)
  Input.update
  check(Input.gets=='z한')
end
puts 'MKXP Korean + English + confirm ordering + deletion PASS'
