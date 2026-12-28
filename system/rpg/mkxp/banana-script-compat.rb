# encoding: UTF-8
# Narrow, in-memory compatibility rules inspired by the documented fixes in
# Kawariki mkxp/patches.rb (bb5ea9a) and rpgmakermlinux-cicpoffs
# Kawariki-patches/patches.rb (5af2721). No third-party port scripts copied.
# Compatible with Ruby 1.8 through 3.x; never remove whole game scripts.
module BananaScriptCompat
  # A Windows RGSS Winsock shim and the CableClub native socket adapter cannot
  # share the same Ruby constants. Match both sides before scoping the shim to
  # Windows: the plugin's existing MKXP branch still loads real Ruby sockets.
  def self.cable_club_native_index(scripts)
    scripts.each_with_index do |section,index|
      next unless section.is_a?(Array) && section[1] == 'CableClub' && section[3].is_a?(String)
      src=section[3]
      begin
        if src =~ /^[ \t]*if[ \t]+\$MKXP[ \t]*\r?\n[ \t]*require[ \t]+['"]socket['"][ \t]*\r?\n[ \t]*require[ \t]+['"]io\/wait['"]/ &&
           src =~ /\bTCPSocket\.open[ \t]*\(/
          return index
        end
      rescue StandardError
        # A corrupt section should not block other compatibility rules.
      end
    end
    nil
  end
  def self.windows_sockets_section?(name, src)
    name == 'Sockets' && !src.include?("unless defined?($MKXP) && $MKXP\n") && src.include?('Win32API') && src =~ /\b(?:ws2_32|wsock32)(?:\.dll)?\b/i &&
      src =~ /^[ \t]*class[ \t]+Socket[ \t]*\r?$/ &&
      src =~ /^[ \t]*class[ \t]+TCPSocket[ \t]*<[ \t]*Socket[ \t]*\r?$/ &&
      src =~ /^[ \t]*class[ \t]+SocketError[ \t]*<[ \t]*StandardError[ \t]*\r?$/ &&
      src !~ /^(?:__END__|[ \t]*(?:BEGIN|END)[ \t]*\{)/
  end
  def self.windows_only_script(src)
    # Preserve an original shebang/magic comment (Ruby checks line one or two).
    head = src[/\A(?:[ \t]*\#[^\n]*\n)*/]
    head + "unless defined?($MKXP) && $MKXP\n" + src[head.length..-1] + "\nend\n"
  end
  # Embedded Ruby may know the encoding without registering the constants
  # exposed by the standalone interpreter. Only fill the alias that stock
  # Ruby has; don't substitute a String or change process-wide defaults.
  def self.ensure_utf8_encoding_constant
    return unless defined?(::Encoding) && ::Encoding.respond_to?(:find)
    return if defined?(::Encoding::UTF_8)
    utf8 = ::Encoding.find('UTF-8')
    ::Encoding.const_set(:UTF_8, utf8)
    puts '[MKXP compat] Restored Ruby Encoding::UTF_8 alias'
  rescue ArgumentError => e
    warn("[MKXP compat] Ruby UTF-8 encoding unavailable: #{e.message}")
  end

  # Reborn 19.5's bootstrap opens the original class in OrgBattle, then
  # makes it a DataObject in DataObjects. Ruby cannot change a superclass after
  # the first declaration. Give both files that same class from the start;
  # preserve their order, implementations and serialized class names.
  def self.prepare_reborn_battle_data
    return unless defined?($RGSS_SCRIPTS) && $RGSS_SCRIPTS.is_a?(Array)
    return if Object.const_defined?(:DataObject) || Object.const_defined?(:BTPokemon)
    return unless $RGSS_SCRIPTS.any? { |section|
      section.is_a?(Array) && section[3].is_a?(String) &&
        section[3].include?('Scripts/Reborn/Bootstrap.rb') &&
        section[3].include?('Scripts/ScriptLoader.rb')
    }
    boot = reborn_read('Scripts/Reborn/Bootstrap.rb', 128 * 1024)
    org = reborn_read('Scripts/OrgBattle.rb', 512 * 1024)
    data = reborn_read('Scripts/DataObjects.rb', 512 * 1024)
    return unless boot && org && data
    org_pos = boot.index(/^[ \t]*['"]OrgBattle['"][ \t]*,/)
    data_pos = boot.index(/^[ \t]*['"]DataObjects['"][ \t]*,/)
    return unless org_pos && data_pos && org_pos < data_pos
    return unless org =~ /^class BTPokemon[ \t]*\r?$/ &&
                  data =~ /^class DataObject[ \t]*\r?$/ &&
                  data =~ /^class BTPokemon < DataObject[ \t]*\r?$/ &&
                  data =~ /^class BTTrainerData < DataObject[ \t]*\r?$/
    base = Class.new
    Object.const_set(:DataObject, base)
    Object.const_set(:BTPokemon, Class.new(base))
    puts '[MKXP compat] Matched Reborn battle data class order'
  rescue SystemCallError, ArgumentError => e
    warn("[MKXP compat] Reborn initializer skipped: #{e.class}: #{e.message}")
  end

  # Windows Reborn includes a PE Discord Rich Presence extension under
  # a .so filename. This optional script must not block gameplay on Linux.
  def self.reborn_foreign_discord?
    return false unless RUBY_PLATFORM.include?('linux')
    head = File.open('gems/discord.so','rb') { |f| f.read(64) }
    return false unless head && head.bytesize >= 20
    return true if head[0,2] == 'MZ'
    if RUBY_PLATFORM.include?('aarch64') && head[0,4] == "\x7fELF" && head.getbyte(5)==1
      return head[18,2].unpack('v')[0] != 183 # EM_AARCH64
    end
    false
  rescue SystemCallError
    false
  end

  def self.reborn_bootstrap_without_foreign_discord(source)
    line = /^([ \t]*)!\$joiplay \? 'Online\/DiscordRichPresence' : nil,(?=[ \t]*\r?$)/
    return source unless source.scan(line).length == 1
    source.sub(line,'\1nil,')
  end

  # Reused optional Rich Presence bootstrap can have a different filename.
  # Only inspect literal relative script paths and retain all other code.
  def self.optional_discord_entry_source(source)
    return source unless source.include?('eval(File.read(') && reborn_foreign_discord?
    entry = /^([ \t]*)eval\(File\.read\(("Scripts\/(?:[\w-]+\/)*[\w-]+\.rb")\)\)(?=[ \t]*\r?$)/
    source.gsub(entry) do |line|
      indent, literal = $1, $2
      path = literal[1...-1]
      contents = reborn_read(path, 128 * 1024)
      if (contents && reborn_bootstrap_without_foreign_discord(contents) != contents) ||
         (path == 'Scripts/Reborn/Bootstrap.rb' && source.include?('eval(File.read("Scripts/ScriptLoader.rb"))'))
        indent + 'eval(BananaScriptCompat.reborn_bootstrap_without_foreign_discord(File.read(' + literal + ')))'
      else
        line
      end
    end
  end

  def self.reborn_message_loader_source(source, filename)
    return source unless filename == 'Scripts/PBIntl.rb'
    return source unless source.include?('def loadMessageFile(filename)') &&
                         source.include?('@messages = Marshal.load(f)')
    call = /Kernel\.pbRgssOpen(?=\(filename, "rb"\) \{ \|f\|)/
    return source unless source.scan(call).length == 1
    source.sub(call, 'pbRgssOpen')
  end

  # Map 051 and 753 call Reborn's private top-level ticket methods on
  # Kernel. Keep that receiver: the original methods share its viewport.
  def self.reborn_ticket_event_source(script)
    case script
    when /\A[ \t]*Kernel\.pbTicket(Viewport|Clear)[ \t\r\n]*\z/
      script.sub(/Kernel\.pbTicket(Viewport|Clear)/, 'Kernel.__send__(:pbTicket\1)')
    when /\A[ \t]*Kernel\.pbTicketText\([0-6]\)[ \t\r\n]*\z/
      script.sub(/Kernel\.pbTicketText\(([0-6])\)/, 'Kernel.__send__(:pbTicketText, \1)')
    else
      script
    end
  end

  # Reborn's optional narration is a private, top-level method. Keep the
  # explicit Kernel receiver because the command window has a separate
  # zero-argument tts accessor; don't change Kernel's global visibility.
  def self.reborn_command_speech_source(source, filename)
    return source unless filename == 'Scripts/SW Subclasses.rb' &&
      source.include?('class Window_CommandPokemon < Window_DrawableCommand') &&
      source.include?('attr_accessor :tts')
    first = /(^[ \t]*def commands=\(value\)[ \t]*\r?\n[ \t]*@commands = value[ \t]*\r?\n[ \t]*)Kernel\.tts\(@commands\[0\]\)(?=[ \t]+if @commands && @commands\[0\] && @tts[ \t]*\r?$)/
    changed = /(^[ \t]*def item_changed[ \t]*\r?\n[ \t]*super[ \t]*\r?\n[ \t]*)Kernel\.tts\(@commands\[self\.index\]\)(?=[ \t]+if @commands && @tts[ \t]*\r?$)/
    out = source
    out = out.sub(first, '\1Kernel.__send__(:tts, @commands[0])') if source.scan(first).length == 1
    out = out.sub(changed, '\1Kernel.__send__(:tts, @commands[self.index])') if source.scan(changed).length == 1
    out
  end

  # These bundled pixel fonts put some Korean ink below the Latin baseline.
  # Give affected formatted glyphs a small amount of room at the lower edge
  # of the window without changing the original font, line metrics, or wrapping.
  NATIVE_HANGUL_LIFT = {
    'PokemonEmerald' => 3
    # The Infinity battle window handles its bitmap offset independently.
  }.freeze
  def self.formatted_hangul_y_adjustment(font, glyph)
    lift = NATIVE_HANGUL_LIFT[font]
    return 0 unless lift && glyph.is_a?(String) && !glyph.empty?
    lead = glyph.respond_to?(:getbyte) ? glyph.getbyte(0) : glyph[0]
    return 0 unless lead && lead >= 0xE0
    cp = glyph.unpack('U').first
    return 0 unless cp && cp >= 0xAC00 && cp <= 0xD7A3
    lift
  rescue ArgumentError
    0
  end

  def self.formatted_hangul_baseline_source(source)
    header = /^def drawSingleFormattedChar\(bitmap,[ \t]*ch\)[ \t]*\r?$/
    return source unless source.scan(header).size == 1 &&
      source.include?('def drawFormattedChars(') && !source.include?('BananaScriptCompat.formatted_hangul_y_adjustment')
    start = source.index(header)
    finish = source.index(/^end[ \t]*\r?$/, start)
    return source unless finish
    body = source[start...finish]
    anchor = /^([ \t]*)offset[ \t]*=[ \t]*0[ \t]*(\r?\n)(?=[ \t]*if ch\[9\] # shadow)/
    return source unless body.include?('ch[12]') && body.include?('ch[13]') && body.scan(anchor).size == 1
    patched = body.sub(anchor) do |line|
      indent, newline = $1, $2
      line +
        indent + 'banana_lift = BananaScriptCompat.formatted_hangul_y_adjustment(ch[12], ch[0])' + newline +
        indent + 'if banana_lift != 0' + newline +
        indent + '  ch = ch.dup' + newline +
        indent + '  ch[2] -= banana_lift' + newline +
        indent + 'end' + newline
    end
    source[0...start] + patched + source[finish..-1]
  end

  # Only reduce the number of rendered and updated particles in a verified
  # RPG::Weather implementation. Keep weather powers, tone, flash, and game
  # state; leave unknown scripts byte-identical. Config is read at launch.
  # These two hooks are confined to known cosmetic plugins. Keep the
  # rest of their initialization and the original character update intact.
  def self.light_map_sprite_effect_source(src)
    return src unless ENV['BANANA_MKXP_PERFORMANCE']=='on'
    if src.include?('Shadow_Path = "Graphics/Characters/shadow"') &&
       src.include?('Always_Give_Shadow_If_Event_Name_Has') &&
       src.include?('UPDATED_FOR_STAIR_SCRIPT')
      anchor = /^(def pbShouldGetShadow\?\(event\))(\r?\n)(?=[ \t]*return true if event\.is_a\?\(Game_Player\))/
      return src unless src.scan(anchor).size == 1
      src.sub(anchor) { $1+$2+'  return false # BananaOS: cosmetic character shadows only'+$2 }
    elsif src.include?('Footprints for v17') && src.include?('@steps << [fstep,') &&
          src.include?('Graphics/Characters/steps')
      anchor = /^(  def update)(\r?\n)(    footsteps_update)(\r?\n)(?=    @old_x \|\|= @character\.x)/
      return src unless src.scan(anchor).size == 1
      src.sub(anchor) { $1+$2+$3+$4+'    return # BananaOS: skip visual footprint sprites'+$4 }
    else
      src
    end
  end

  def self.light_weather_source(src)
    return src unless ENV['BANANA_MKXP_PERFORMANCE']=='on' &&
      src.include?('module RPG') && src.include?('class Weather') &&
      src.include?('def ensureSprites') && src.include?('def max=(max)') &&
      src.include?('@viewport.tone.set(') && src.include?('@weatherTypes[@type]') &&
      src.match(/@max[ \t]*=[ \t]*\[\[max,[ \t]*0\]\.max,[ \t]*40\]\.min/) &&
      !src.include?('banana_weather_visual_limit')
    visible = /(\bsprite\.visible[ \t]*=[ \t]*\(i[ \t]*<=[ \t]*)@max(?=\))/
    update = /^    def update[ \t]*\r?\n.*?^    end[ \t]*\r?$/m
    particle_loop = /^(      for i in 1\.\.)@max([ \t]*\r?\n)(?=[ \t]*sprite[ \t]*=[ \t]*@sprites\[i\])/
    return src unless src.scan(visible).size == 3 && src.scan(update).size == 1
    body=src[update]
    return src unless body.scan(particle_loop).size == 1
    revised=src.sub(update) { body.sub(particle_loop, '\1banana_weather_visual_limit\2') }
    revised=revised.gsub(visible, '\1banana_weather_visual_limit')
    revised.sub(/^([ \t]*def ensureSprites[ \t]*)(\r?\n)/) do
      h,eol=$1,$2
      ['    def banana_weather_visual_limit', '      (@max + 1) / 2', '    end', h, ''].join(eol)
    end
  end

  def self.reborn_loaded_script_source(source, filename)
    source = light_weather_source(source) if filename == 'Scripts/FieldWeather.rb'
    source = formatted_hangul_baseline_source(source) if filename == 'Scripts/DrawText.rb'
    source = light_text_external_source(source, filename) if ENV['BANANA_MKXP_FONT_EFFECTS'] == 'lightweight'
    if source.include?('def pbExecuteScript(script)') && source.include?('def command_355')
      call = /(^[ \t]*def pbExecuteScript\(script\)[ \t]*\r?\n[ \t]*result = )eval\(script\)(?=[ \t]*\r?\n[ \t]*return result[ \t]*\r?$)/
      return source unless source.scan(call).length == 1 && source.include?('def command_355')
      source.sub(call, '\1eval(BananaScriptCompat.reborn_ticket_event_source(script))')
    elsif source.include?('def pbTicketViewport') && source.include?('def pbTicketText(textno)') && source.include?('def pbTicketClear')
      # Map 753 also opens and closes a viewport without ever adding text.
      call = /(^[ \t]*def pbTicketClear[ \t]*\r?\n[ \t]*)@sprites\.clear(?=\r?\n[ \t]*@viewport\.dispose\r?\n[ \t]*end\b)/
      return source unless source.scan(call).length == 1 && source.include?('def pbTicketViewport') &&
                           source.include?('def pbTicketText(textno)')
      source.sub(call, '\1@sprites.clear if @sprites')
    else
      reborn_command_speech_source(reborn_message_loader_source(source, filename), filename)
    end
  end

  def self.reborn_script_loader_source(source)
    return source unless source.include?('def loadScript(file)') && source.include?('SCRIPTS.each do |path|')
    call = /\A[ \t]*eval\(code, nil, file\)(?=[ \t]*\r?$)/
    return source unless source.lines.grep(call).length == 1
    source.sub(/^([ \t]*)eval\(code, nil, file\)(?=[ \t]*\r?$)/,
               '\1eval(BananaScriptCompat.reborn_loaded_script_source(code, file), nil, file)')
  end

  def self.reborn_read(path, limit)
    return unless File.file?(path) && File.size(path) <= limit
    File.open(path, 'rb') { |f| f.read(limit + 1) }
  end


  # That specific v21.1 plugin declares the same existing data box twice:
  # once with BitmapWrapper, once with Sprite. Keep the original Sprite
  # class and both method bodies; don't change any downloaded game files.
  def self.npb_battle_ui_source(source, filename)
    return source unless filename == "[NPB's Battle UI v21.1] Script.rb"
    return source unless defined?(::Battle::Scene::PokemonDataBox) && defined?(::Sprite)
    klass = ::Battle::Scene::PokemonDataBox
    return source unless klass.is_a?(Class) && klass.superclass.equal?(::Sprite)
    wrapper = /^(class Battle::Scene::PokemonDataBox[ \t]+<[ \t]+)BitmapWrapper([ \t]*\r?)$/
    sprite = /^class Battle::Scene::PokemonDataBox[ \t]+<[ \t]+Sprite[ \t]*\r?$/
    return source unless source.scan(wrapper).length == 1 && source.scan(sprite).length == 1
    return source unless source.index(wrapper) < source.index(sprite)
    puts '[MKXP compat] Reopened NPB battle data box with its existing Sprite superclass'
    source.sub(wrapper, '\\1Sprite\\2')
  end

  # Only bridge the exact Link Charm map callback that invokes a private
  # inherited method on Player; preserve the receiver, arguments and result.
  # Other plugins and other calls to the charm system keep Ruby visibility.
  def self.tower_link_charm_source(source, filename)
    # Detect both callbacks by their event and condition, not their filename.
    map_enter = /^(EventHandlers\.add\(:on_enter_map, :clear_link_charm,[ \t]*\r?\n[ \t]*proc \{ \|_old_map_id\|[ \t]*\r?\n[ \t]*if )(\$player)\.activeCharm\?\((?=:LINKCHARM\))/
    wild = /^(EventHandlers\.add\(:on_wild_pokemon_created, :link_charm_perfect_iv,[ \t]*\r?\n[ \t]*proc \{ \|pkmn\|[ \t]*\r?\n[ \t]*if )(\$player)\.activeCharm\?\((?=:LINKCHARM\))/
    map_count = source.scan(map_enter).length
    wild_count = source.scan(wild).length
    if map_count == 1 && wild_count <= 1
      puts '[MKXP compat] Link Charm map and encounter callbacks retain the Player receiver'
      return source.sub(map_enter, '\1\2.__send__(:activeCharm?, ').sub(wild, '\1\2.__send__(:activeCharm?, ')
    end
    return source if map_count > 0 || wild_count > 0
    # Keep the old map-changed compatibility narrow until its full callback
    # shape has been validated independently.
    return source unless filename == '[Charms Compilation] Link_Charm.rb'
    return source unless source.include?("on_map_changed") && source =~ /LINK_?CHARM/i
    patch = /(\$player)\.activeCharm\?[ \t]*\([ \t]*(?=:LINK_?CHARM\b)/i
    return source unless source.scan(patch).size == 1
    puts '[MKXP compat] Link Charm map callback retains the Player receiver'
    source.sub(patch, '\1.__send__(:activeCharm?, ')
  end

  # Delta Speed Up calls the top-level Essentials command method on Kernel.
  # Keep the game receiver and block; invoke the private method implicitly
  # rather than changing its visibility globally.
  def self.delta_speed_commands_source(source, filename)
    return source unless source.include?('def pbMessage(message, commands = nil') &&
                         source.include?('pbMessageDisplay(msgwindow, message, true,')
    call = /^( *next )Kernel\.pbShowCommands(?=\(msgwndw, commands, cmdIfCancel, defaultCmd, &block\)[ \t]*\r?$)/
    return source unless source.scan(call).length == 1
    puts '[MKXP compat] Choice window retains the original private method receiver'
    source.sub(call, '\1pbShowCommands')
  end

  # Some older Essentials plugins define a receiver API at the top level,
  # so Ruby installs it as a private Object method. The same plugin then
  # calls it explicitly on Player throughout encounters, items and battles.
  # Honor that intended receiver only; don't expose it on Object or change
  # the implementation. Scope to the matching player state and original body.
  def self.player_charm_api_source(source)
    body = /^def activeCharm\?\(charm\)\r?\n[ \t]+if CharmConfig::ACTIVE_CHARM\r?\n[ \t]+\$player\.initializeCharms if !\$player\.charmsActive\r?\n[ \t]+return \$player\.charmsActive\[charm\]\r?\n[ \t]+else\r?\n[ \t]+return \$bag\.has\?\(charm\)\r?\n[ \t]+end\r?\nend(?=\r?$)/
    return source unless source.scan(body).length == 1 &&
                         source =~ /^class Player(?:[ \t]*<[^\r\n]*)?\r?$/ &&
                         source =~ /^[ \t]+attr_accessor :charmsActive\r?$/ &&
                         source =~ /^[ \t]+def initializeCharms\r?$/
    source + <<'RUBY'

Player.class_eval do
  if private_method_defined?(:activeCharm?) && instance_method(:activeCharm?).owner == Object
    public :activeCharm?
    puts '[MKXP compat] Exposed the legacy charm query on Player only'
  end
end
RUBY
  end

  def self.plugin_source(source, filename)
    source = npb_battle_ui_source(source, filename)
    source = player_charm_api_source(source)
    source = tower_link_charm_source(source, filename)
    delta_speed_commands_source(source, filename)
  end

  # Uranium's startup rescues localization errors. Surface the requested
  # resource and exception before that rescue without changing saved language.
  def self.audit_language(path)
    name = path.is_a?(String) ? path.tr('\\', '/').split('/').last : nil
    name = '(none)' unless name && name =~ /\A[A-Za-z0-9_.-]{1,80}\z/
    result = yield(path)
    puts "[MKXP locale] Uranium message load returned #{result.nil? ? 'nil' : 'a value'} for #{name}"
    result
  rescue StandardError => e
    warn("[MKXP locale] Uranium message load raised #{e.class} for #{name}")
    raise
  end

  def self.native_fonts_ready?(names)
    return false unless defined?($MKXP) && $MKXP && defined?(Font) && Font.respond_to?(:exist?)
    return false unless names.is_a?(Array) && (1..128).include?(names.length)
    names.all? { |name| name.is_a?(String) && !name.empty? && Font.exist?(name) }
  end

  # Shared RGSS installer copies fonts into Windows even when MKXP already
  # loaded them. Skip only when its own required family list is satisfied.
  def self.legacy_font_installer_source(source)
    return source unless source.include?('module FontInstaller') &&
      source.include?('AddFontResource') && source.include?('WriteProfileString') &&
      source.include?('Font.exist?(Names[i])') && source =~ /^[ \t]*Names[ \t]*=[ \t]*\[/
    installer = /^[ \t]*def self\.install[ \t]*\r?\n/
    return source unless source.scan(installer).size == 1
    source.sub(installer) do |header|
      header + "    return if BananaScriptCompat.native_fonts_ready?(Names)\n"
    end
  end

  # Infinity's legacy installer copies to a fake Windows Fonts directory
  # and may exit to relaunch Game.exe. MKXP has already mounted Fonts/.
  def self.infinity_uses_bundled_fonts?
    return false unless defined?($MKXP) && $MKXP && defined?(Font) && Font.respond_to?(:exist?)
    if Font.exist?('PokemonInfinityKR') && Font.exist?('PokemonInfinityKRNarrow')
      puts '[MKXP compat] Infinity uses its bundled fonts; Windows font installation skipped'
      return true
    end
    false
  end

  # Infinity 3.3.4's legacy message archive contains UTF-8 text serialized
  # by Ruby 1.8 without encoding tags. Restore tags for both message tables,
  # including non-ASCII keys, while keeping OrderedHash insertion order.
  def self.infinity_message_table(path, table)
    return table unless table.is_a?(Array) && ''.respond_to?(:force_encoding)
    return table unless ['Korean/messages.dat', 'Data/messages.dat'].include?(path)
    normalized = infinity_message_value(table, {})
    puts "[MKXP locale] Infinity loaded #{path}"
    normalized
  end

  def self.infinity_message_value(value, memo)
    key = value.object_id
    return memo[key] if memo.key?(key)
    if value.is_a?(String) && value.encoding.name == 'ASCII-8BIT'
      utf8 = value.dup.force_encoding('UTF-8')
      memo[key] = utf8.valid_encoding? ? utf8 : value
    elsif value.is_a?(Array)
      result = []
      memo[key] = result
      value.each { |entry| result << infinity_message_value(entry, memo) }
      result
    elsif value.class == Hash || (defined?(::OrderedHash) && value.class == ::OrderedHash)
      result = value.class.new
      memo[key] = result
      value.keys.each do |entry|
        result[infinity_message_value(entry, memo)] = infinity_message_value(value[entry], memo)
      end
      result
    else
      value
    end
  end

  # Uranium's Korean CJK script uses UTF-8 byte regexes from RGSS1.
  # Modern Ruby needs Unicode regexes, including at the caller where the
  # word regex is interpolated. Keep the original character ranges.
  def self.uranium_cjk_source(src)
    literals = {
      'HanZi' => '/[\\u4E00-\\u9FA5]/',
      'Kana' => '/[\\u3041-\\u3093\\u30A1-\\u30F6\\u30FC]/',
      'HangulSyllables' => '/[\\uAC00-\\uD7AF]/',
      'HangulJamo' => '/[\\u1100-\\u11FF]/',
      'HangulJamoExtendedA' => '/[\\uA960-\\uA97F]/',
      'HangulJamoExtendedB' => '/[\\uD7B0-\\uD7FF]/',
      'HangulCompatibilityJamo' => '/[\\u3131-\\u318F]/',
      'FullWidthLatin' => '/[\\uFF21-\\uFF3A\\uFF41-\\uFF5A]/',
      'FullWidthNumber' => '/[\\uFF10-\\uFF19]/',
      'NotAllowedAtStartFullWidth' => '/[\\u2019\\u201D\\u2026\\u203A\\u3001-\\u3002\\u3009\\u300B\\u300D\\u300F\\u3011\\u3015\\u3017\\uFE5E\\uFF01\\uFF09\\uFF0C-\\uFF0D\\uFF1A-\\uFF1B\\uFF1E-\\uFF1F\\uFF3D\\uFF5E]/',
      'NotAllowedAtEndFullWidth' => '/[\\u2018\\u201C\\u2039\\u3008\\u300A\\u300C\\u300E\\u3010\\u3014\\u3016\\uFE5D\\uFE64\\uFF08\\uFF1C]/',
    }
    prefixes = literals.keys + ['Hangul', 'CJK', 'WordRegexp']
    return src unless prefixes.all? { |name| src.scan(/^[ \t]+#{name} = \/[^\r\n]+\/(?:(?:n)?)(?=\r?$)/).length == 1 }
    out = src.gsub(/^([ \t]+)(\w+) = (\/[^\r\n]+\/)(n?)(?=\r?$)/) do |line|
      indent, name, regexp, modifier = $1, $2, $3, $4
      if literals.key?(name)
        indent + name + ' = ' + literals[name]
      elsif prefixes.include?(name) && modifier == 'n'
        indent + name + ' = ' + regexp
      else
        line
      end
    end
    out
  end

  # The legacy BitmapCache embeds a Ruby 1.8 WeakRef built on Thread.critical
  # and object IDs. A per-reference WeakMap provides true weak references
  # without changing Ruby's Thread API or other games' bitmap handling.
  def self.uranium_bitmap_cache_source(src)
    block = /^class WeakRef\r?\n[ \t]*@@id_map[^\r\n]*\r?\n.*?^end(?=\r?$)/m
    return src unless src.scan(block).length == 1 &&
      src.include?('Thread.critical = __old_status') &&
      src.include?('ObjectSpace._id2ref(@__id)') &&
      src.include?('class WeakHashtable') &&
      src.scan(/\bWeakRef\.new\(/).length == 1
    src.sub(block, <<'WEAKREF').sub(/\bWeakRef\.new\(/, 'UraniumBitmapWeakRef.new(')
class UraniumBitmapWeakRef
  def initialize(object)
    @targets = ObjectSpace::WeakMap.new
    @targets[self] = object
  end

  def __getobj__
    @targets[self]
  end

  def weakref_alive?
    @targets.key?(self)
  end
end
WEAKREF
  end

  # The RGSS1 archive IO workaround calls a private Kernel method and
  # silently falls back to English on MKXP. MKXP itself can decode these
  # Marshal messages directly through its mounted game directory/archive.
  def self.uranium_message_source(src)
    legacy = /(^[ \t]*def loadMessageFile\(filename\)\r?\n[ \t]*begin\r?\n)([ \t]*)Kernel\.pbRgssOpen\(filename,[ \t]*"rb"\)\{\|f\|\r?\n[ \t]*@messages=Marshal\.load\(f\)\r?\n[ \t]*\}(?=\r?\n[ \t]*if !@messages\.is_a\?\(Array\))/
    return src unless src.scan(legacy).length == 1
    src.sub(legacy, '\1\2@messages=load_data(filename)')
  end

  # The Windows FMOD wrapper already saves every native RGSS audio method
  # and has a fallback path. Select that path on MKXP, keeping the game's
  # BGM/SFX volumes and leaving the Windows backend unchanged off MKXP.
  def self.uranium_native_audio_source(src)
    start = /^([ \t]*Kernel\.load_module\("RGSS FmodEx\.dll","Init_FmodEx"\)\r?\n[ \t]*::FmodEx\.init\(64\)\r?\n(?:[ \t]*#[^\r\n]*\r?\n)*[ \t]*@library = ::FmodEx)(?=\r?$)/
    return src unless src.scan(start).length == 1 &&
      src.include?('@bgm_play = method(:bgm_play)') && src.include?('@se_play = method(:se_play)')
    src.sub(start) do |init|
      "  if defined?($MKXP) && $MKXP\n    @library = :mkxp_native\n  else\n" + init + "\n  end"
    end.gsub('if(@library != ::FmodEx)', 'if(@library == :mkxp_native || @library != ::FmodEx)')
  end

  # This Infinity localization leaves its particle methods at the Ruby
  # top level, where they are private. Invoke them only from its known
  # substitution callbacks without changing method visibility globally.
  def self.infinity_josa_source(name, src)
    if name == 'Messages' || name == 'Intl_Messages'
      callback = /^([ \t]*(?:text|string)\.gsub!\([^\r\n]+\)[ \t]*\{[ \t]*\$1)\.(with_josa[2-6]?)\(("[^"\r\n]*")\)([ \t]*\}[ \t]*)(?=\r?$)/
      calls = src.scan(callback)
      return src unless calls.size == 11
      return src unless calls.map { |match| match[1] }.uniq.sort ==
        %w[with_josa with_josa2 with_josa3 with_josa4 with_josa5 with_josa6]
      src.gsub(callback) do
        head, method, arg, tail = $1, $2, $3, $4
        head + '.__send__(:' + method + ', ' + arg + ')' + tail
      end
    elsif name == 'hangul' && src.include?('def separate') && src.include?('def with_josa3(josa)') &&
          src.include?("ch.unpack('U*').each do |c|")
      # The unchanged game logic round-trips unlisted symbols as one Unicode
      # scalar; Ruby 3 Integer no longer supplies Ruby 1.8's Integer#to_a.
      fallback = /^([ \t]*separated << )c\.to_a\.pack\('U'\)(?=[ \t]*\r?$)/
      return src unless src.scan(fallback).size == 1
      src.sub(fallback) { $1 + "[c].pack('U')" }
    else
      src
    end
  end

  # Essentials defines this as a top-level, private Ruby method. Match the
  # post-battle caller, not arbitrary Kernel calls or game names.
  def self.legacy_evolution_call_source(name, src)
    return src unless name == 'PField_Battles' &&
      src.include?('def pbEvolutionCheck(currentlevels)') &&
      src.include?('PokemonEvolutionScene.new')
    call = /^([ \t]*newspecies = )Kernel\.pbCheckEvolution(?=\(pokemon\)[ \t]*\r?\n[ \t]*if newspecies>0[ \t]*\r?$)/
    return src unless src.scan(call).length == 1
    src.sub(call, '\1pbCheckEvolution')
  end

  # The battle message window can reuse its original bitmap (-6) or
  # allocate a new one (default -1). The game's renderer subtracts this
  # offset, so retention/reallocation can move the same word by five pixels.
  # Window_DrawableCommand#refresh calls pbDoEnsureBitmap on the window.
  # Preserve the authored offset only for the verified option-list renderer:
  # the shared helper is also used by the tightly clipped dialogue windows.
  def self.preserve_options_bitmap_offset_source(src)
    header = /^(class Window_PokemonOption < Window_DrawableCommand)(\r?\n)/
    return src unless src.scan(header).size == 1 &&
      src.include?('def drawItem(index,count,rect)') && src.include?('class SliderOption < ControlOption') &&
      !src.include?('banana_options_saved_offset')
    src.sub(header) do
      h, eol = $1, $2
      [h,
       '  def pbDoEnsureBitmap(bitmap, width, height)',
       '    if bitmap && !bitmap.disposed? && (bitmap.width < width || bitmap.height < height) &&',
       '       bitmap.instance_variable_defined?(:@text_offset_y) && bitmap.respond_to?(:text_offset_y)',
       '      banana_options_saved_offset = bitmap.text_offset_y',
       '    end',
       '    replacement = super',
       '    if !banana_options_saved_offset.nil? && replacement.respond_to?(:text_offset_y=)',
       '      replacement.text_offset_y = banana_options_saved_offset',
       '    end',
       '    replacement',
       '  end',
       '  private :pbDoEnsureBitmap',
       ''].join(eol)
    end
  end

  def self.infinity_battle_window_source(name,src)
    if name == 'PokeBattle_Scene'
      return src unless src.include?('def pbSetMessageMode(mode)') && src.include?('msg = h10px(msg)')
      call = /^([ \t]*)(@sprites\["messagewindow"\]=Window_AdvancedTextPokemon\.new\(""\))(\r?\n)/
      return src unless src.scan(call).length == 1
      src.sub(call) { $1+$2+$3+$1+'@sprites["messagewindow"].instance_variable_set(:@banana_infinity_battle_text,true)'+$3 }
    elsif name == 'SpriteWindow_text'
      return src unless src.include?('class Window_AdvancedTextPokemon < SpriteWindow_Base')
      call = /^([ \t]*)(self\.contents=pbDoEnsureBitmap\(oldcontents,@bitmapwidth,@bitmapheight\))(\r?\n)(?=[ \t]*self\.oy=@scrollY)/
      return src unless src.scan(call).length == 1
      src.sub(call) do
        $1+$2+$3+$1+'self.contents.text_offset_y = -1 if @banana_infinity_battle_text && self.contents.respond_to?(:text_offset_y=)'+$3
      end
    else
      src
    end
  end

  def self.essentials_trainer_event(script)
    script.gsub(/^([ \t]*)Kernel\.pbNoticePlayer\(get_character\(0\)\)(?=[ \t]*\r?$)/,
                '\1Kernel.__send__(:pbNoticePlayer, get_character(0))')
  end

  def self.essentials_trainer_source(name,src)
    case name
    when 'PField_Field'
      return src unless src.include?('def pbTrainerIntro(symbol)') && src.include?('pbGlobalLock')
      src.sub(/Kernel\.pbPlayTrainerIntroME(?=\(trtype\))/, 'pbPlayTrainerIntroME').
        sub(/Kernel\.pbTrainerTypeCheck(?=\(symbol\))/, 'pbTrainerTypeCheck')
    when 'PSystem_Utilities'
      look = /^([ \t]*pbTurnTowardEvent\(\$game_player,event\)\r?\n[ \t]*)Kernel\.pbMoveTowardPlayer(?=\(event\)\r?\nend)/
      return src unless src.include?('def pbNoticePlayer(event)')
      src.sub(look, '\1pbMoveTowardPlayer')
    when 'Interpreter'
      call = /(^[ \t]*def pbExecuteScript\(script\)\r?\n[ \t]*begin\r?\n[ \t]*result = )eval\(script\)(?=\r?\n[ \t]*return result)/
      return src unless src.scan(call).length == 1
      src.sub(call,'\1eval(BananaScriptCompat.essentials_trainer_event(script))')
    else
      src
    end
  end

  # Archive markers are ASCII. A legacy section can carry CP949/Windows
  # bytes while labelled UTF-8. Probe a byte copy without changing source
  # encoding or blocking the remaining (independently guarded) sections.
  def self.archive_probe_text(source)
    return source unless source.respond_to?(:valid_encoding?) && !source.valid_encoding?
    # MKXP's embedded Ruby knows this encoding but may omit the BINARY alias.
    source.dup.force_encoding('ASCII-8BIT')
  end

  # Kawariki's upstream Event Trigger Labels replacement addresses a Windows
  # DL pointer dependency. Keep the game's event logic; replace only the
  # verified Windows key-state bridge with the existing in-process API.
  def self.kawariki_event_keys(src)
    return src unless src.include?('$imported[:TH_EventTriggerLabels] = true') &&
      src.include?('th_any_key_pressed_check_update') &&
      src.include?('def self.any_key_pressed?')
    api = /^([ \t]*GetKeyboardState[ \t]*=[ \t]*Win32API\.new\("user32\.dll",[ \t]*"GetKeyboardState",[ \t]*)"I"([ \t]*,[ \t]*"I"\)[ \t]*)(?=\r?$)/
    alloc = /^([ \t]*@state[ \t]*=[ \t]*)DL::CPtr\.new\(DL\.malloc\(256\),[ \t]*256\)(?=[ \t]*\r?$)/
    call = /^([ \t]*GetKeyboardState\.call\()@state\.to_i(\)(?=[ \t]*\r?$))/
    test = /^([ \t]*@any_key_pressed[ \t]*=[ \t]*Keys_To_Check\.any\?\{\|key\|[ \t]*)@state\[key\]([ \t]*&[ \t]*DOWN_STATE_MASK[ \t]*==[ \t]*DOWN_STATE_MASK[ \t]*\}(?=[ \t]*\r?$))/
    return src unless [api, alloc, call, test].all? { |pattern| src.scan(pattern).length == 1 }
    patched = src.sub(api, '\1"P"\2').sub(alloc, '\1[0].pack("C") * 256')
    patched.sub(call, '\1@state\2').sub(test, '\1(@state.respond_to?(:getbyte) ? @state.getbyte(key) : @state[key])\2')
  end

  # PocketRM v0.3.1 documents old Game_Temp declarations such as
  # attr_accessor :$book1 that raise NameError on modern Ruby. Native legacy
  # runtimes remain unchanged. Match only direct, literal declarations in the
  # Game_Temp section; use the parser so comments/strings are never rewritten.
  def self.legacy_game_temp_attrs(name, src)
    return src unless RUBY_VERSION.to_i >= 3 && name == 'Game_Temp'
    return src unless src.include?(':$book')
    require 'ripper'
    ast = Ripper.sexp(src)
    return src unless ast && ast[0] == :program
    replacements = {}
    ast[1].each do |klass|
      next unless klass.is_a?(Array) && klass[0] == :class
      ref = klass[1]
      next unless ref.is_a?(Array) && ref[0] == :const_ref &&
                  ref[1].is_a?(Array) && ref[1][0] == :@const && ref[1][1] == 'Game_Temp'
      body = klass[3]
      next unless body.is_a?(Array) && body[0] == :bodystmt && body[1].is_a?(Array)
      body[1].each do |statement|
        next unless statement.is_a?(Array) && statement[0] == :command
        ident, args = statement[1], statement[2]
        next unless ident.is_a?(Array) && ident[0] == :@ident &&
                    %w[attr_accessor attr_reader attr_writer].include?(ident[1])
        next unless args.is_a?(Array) && args[0] == :args_add_block && args[2] == false
        values = args[1]
        next unless values.is_a?(Array) && !values.empty?
        names = values.map do |v|
          sym = v.is_a?(Array) && v[0] == :symbol_literal && v[1]
          token = sym.is_a?(Array) && sym[0] == :symbol && sym[1]
          token[1] if token.is_a?(Array) && [:@ident, :@gvar].include?(token[0])
        end
        next if names.any? { |n| !n || n !~ /\A(?:[A-Za-z_]\w*|\$book[0-9]+)\z/ }
        next unless names.any? { |n| n =~ /\A\$book[0-9]+\z/ }
        replacements[ident[2][0]] = [ident[1], names]
      end
    end
    return src if replacements.empty?
    # Keep every valid attribute and each original line ending. Verify exact
    # single-line syntax before changing it; dynamic or nested calls stay put.
    src.each_line.with_index(1).map do |line, number|
      rule = replacements[number]
      next line unless rule
      match = /\A([ \t]*)(attr_accessor|attr_reader|attr_writer)[ \t]+(:[^#\r\n]+?)([ \t]*(?:\#[^\r\n]*)?)(\r?\n)?\z/.match(line)
      next line unless match && match[2] == rule[0]
      literals = match[3].split(',').map { |n| n.strip }
      next line unless literals == rule[1].map { |n| ':' + n }
      valid = literals.reject { |n| n =~ /\A:\$book[0-9]+\z/ }
      code = valid.empty? ? 'nil' : rule[0] + ' ' + valid.join(', ')
      match[1] + code + match[4].to_s + match[5].to_s
    end.join
  rescue LoadError, StandardError
    # A missing parser or an unrecognized legacy source must not block launch.
    src
  end

  def self.patch_scripts
    return unless defined?($RGSS_SCRIPTS) && $RGSS_SCRIPTS.is_a?(Array)
    cable_club_native=cable_club_native_index($RGSS_SCRIPTS)
    infinity_message_offsets = $RGSS_SCRIPTS.any? do |old|
      old.is_a?(Array) && old[1] == 'MkxpzScreenFix' && old[3].is_a?(String) &&
        old[3].include?('PokemonInfinityKR') && old[3].include?('bitmap.text_offset_y = -6') &&
        old[3].include?('y -= text_offset_y')
    end
    legacy_trainer_definitions = ['def pbPlayTrainerIntroME(trainertype)', 'def pbNoticePlayer(event)'].all? do |sig|
      $RGSS_SCRIPTS.any? { |old| old.is_a?(Array) && old[3].is_a?(String) && old[3].include?(sig) }
    end
    legacy_evolution_definition = $RGSS_SCRIPTS.any? do |old|
      old.is_a?(Array) && old[3].is_a?(String) &&
        archive_probe_text(old[3]) =~ /^def pbCheckEvolution\(pokemon,[ \t]*item[ \t]*=[ \t]*0\)[ \t]*\r?$/
    end
    has_legacy_uranium_bag=$RGSS_SCRIPTS.any? do |old|
      old.is_a?(Array) && old[1] == 'PScreen_Bag' && old[3].is_a?(String) &&
        archive_probe_text(old[3]) =~ /^class Window_PokemonBag < Window_DrawableCommand[ \t]*\r?$/
    end
    # Enable only for archives that carry this specific Korean Uranium
    # translation and the original startup's saved-language lookup.
    korean_uranium = has_legacy_uranium_bag && $RGSS_SCRIPTS.any? do |old|
      old.is_a?(Array) && old[3].is_a?(String) && old[3].include?('intl_korean.dat')
    end
    # Loose Korean editions may replace the CJK section or select
    # intl_koreantest.dat. The same private archive call can still break
    # language selection; give that repair its own Uranium fingerprint.
    loose_uranium = File.file?('Data/Scripts.rxdata') &&
      !File.file?('Uranium.rgssad') && !File.file?('Game.rgssad') &&
      $RGSS_SCRIPTS.any? { |old|
        old.is_a?(Array) && old[3].is_a?(String) &&
          old[3].include?('PU-Intro1') && old[3].include?('Scene_Intro')
      } &&
      $RGSS_SCRIPTS.any? { |old|
        old.is_a?(Array) && old[3].is_a?(String) &&
          archive_probe_text(old[3]) =~ /intl_korean(?:test)?[.]dat/i
      }
    modern_uranium_cjk = defined?(::Encoding) && (korean_uranium || loose_uranium) && $RGSS_SCRIPTS.any? do |old|
      old.is_a?(Array) && old[1] == 'CJK Utilities' && old[3].is_a?(String) &&
        old[3].include?('module CJKUtils # UNOWN') && old[3].include?('PokemonUraniumKR') &&
        old[3].include?('FullWidthNumber = /(?:\\xef\\xbc[\\x90-\\x99])/') &&
        uranium_cjk_source(archive_probe_text(old[3])) != old[3]
    end
    if modern_uranium_cjk && defined?(::BananaWin32) && ::BananaWin32.respond_to?(:retain_native_rpg_pad!)
      ::BananaWin32.retain_native_rpg_pad!
    end
    uranium_fmod = modern_uranium_cjk && $RGSS_SCRIPTS.any? do |old|
      old.is_a?(Array) && old[1] == 'F-mod main script' && old[3].is_a?(String) &&
        uranium_native_audio_source(archive_probe_text(old[3])) != old[3]
    end
    infinity_fonts = $RGSS_SCRIPTS.any? do |old|
      old.is_a?(Array) && old[1] == 'MkxpzScreenFix' && old[3].is_a?(String) &&
        old[3].include?('specifically for Pokemon Infinity') && old[3].include?('PokemonInfinityKR')
    end
    infinity_korean = infinity_fonts && $RGSS_SCRIPTS.any? do |old|
      old.is_a?(Array) && old[1] == 'Settings' && old[3].is_a?(String) &&
        old[3].include?('LANGUAGES =') && old[3].include?('../Korean/messages.dat')
    end
    # The same old Korean particle implementation is reused by other games.
    # Require the matching decomposer before touching any call sites.
    particle_compat = defined?(::Encoding) && $RGSS_SCRIPTS.any? do |old|
      old.is_a?(Array) && old[3].is_a?(String) &&
        old[3].include?("c.to_a.pack('U')") &&
        infinity_josa_source('hangul',archive_probe_text(old[3])) != old[3]
    end
    total=0
    $RGSS_SCRIPTS.each_with_index do |section,index|
      next unless section.is_a?(Array) && section[3].is_a?(String)
      begin
        src=section[3]
        patched=src.dup
        rules=[]
        attrs = legacy_game_temp_attrs(section[1], patched)
        rules << 'legacy Game_Temp literal attributes on modern Ruby' if attrs != patched
        patched = attrs
        keys = kawariki_event_keys(patched)
        rules << 'Kawariki Event Trigger Labels native keyboard buffer' if keys != patched
        patched = keys
        if cable_club_native && index < cable_club_native && windows_sockets_section?(section[1],src)
          patched=windows_only_script(patched)
          rules << 'CableClub use native MKXP socket'
        end
        discord = optional_discord_entry_source(patched)
        if discord != patched
          patched = discord
          rules << 'skip optional Windows Discord Rich Presence only'
        end
        if src.include?('eval(File.read("Scripts/Reborn/Bootstrap.rb"))') &&
           src.include?('eval(File.read("Scripts/ScriptLoader.rb"))')
          n=patched.sub!('eval(File.read("Scripts/ScriptLoader.rb"))',
                         'eval(BananaScriptCompat.reborn_script_loader_source(File.read("Scripts/ScriptLoader.rb")))')
          rules << 'keep Reborn message archive read on its original receiver' if n
        end
        if section[1] == 'PluginManager' && src.include?('module PluginManager') && src.include?('def self.runPlugins')
          hook = /^([ \t]*)eval\(code, TOPLEVEL_BINDING, fname\)(?=[ \t]*(?:#|\r?$))/
          if src.scan(hook).length == 1
            n=patched.sub!(hook, '\1eval(BananaScriptCompat.plugin_source(code, fname), TOPLEVEL_BINDING, fname)')
            rules << 'targeted plugin compatibility' if n
          end
        end
        # This optional overlay reads native RGSS bitmap pointers through KleinBitmap.dll.
        # Preserve the normal stat animation instead of running an incompatible Windows plugin.
        if section[1] == 'Klein Stat Animation' && src.include?('Stat Down/Up Animation V1 by KleinStudio') &&
           src.include?('alias klein_oldcommonanim pbCommonAnimation') &&
           src =~ /defined\?\(klein_bitmap_version\)[ \t]*&&[ \t]*\r?\n[ \t]*klein_bitmap_version>=1/
          klein = /^([ \t]*)if defined\?\(KLEIN_BFUNCS_WORKING\)[ \t]*&&/
          n=patched.sub!(klein, '\1if !(defined?($MKXP) && $MKXP) && defined?(KLEIN_BFUNCS_WORKING) &&')
          rules << 'Klein Windows-only animation guard' if n
        end
        # BW_Bag is the game's replacement bag, not an extension of the
        # stock view. Switch at its definition, leaving its methods/base intact.
        if has_legacy_uranium_bag && section[1] == 'BW_Bag' &&
           src.include?('class Window_DrawableCommandBag < SpriteWindow_SelectableEx') &&
           src.include?('class PokemonBag_Scene')
          bag = /^class Window_PokemonBag < Window_DrawableCommandBag[ \t]*\r?$/
          if src.scan(bag).length == 1
            n=patched.sub!(bag) do |header|
              "if defined?(Window_PokemonBag) && Window_PokemonBag.superclass.equal?(Window_DrawableCommand)\n" +
                "  Object.send(:remove_const, :Window_PokemonBag)\nend\n" + header
            end
            rules << 'BW_Bag replaces original bag view' if n
          end
        end
        if modern_uranium_cjk
          if section[1] == 'CJK Utilities'
            n = uranium_cjk_source(patched)
            rules << 'Uranium Unicode CJK text matching' if n != patched
            patched = n
          elsif defined?(::ObjectSpace::WeakMap) && section[1] == '*BitmapCache'
            n = uranium_bitmap_cache_source(patched)
            rules << 'Uranium modern bitmap weak references' if n != patched
            patched = n
          elsif src.include?('def getLineBrokenChunks(bitmap,value,width,dims,plain=false)')
            use = /(textmsg\.slice!\(\/[^\r\n]*#\{CJKUtils::WordRegexp::WordRegexp\}[^\r\n]*\/)n(?=\)\))/
            if src.scan(use).length == 1
              n = patched.sub!(use, '\1')
              rules << 'Uranium Unicode dialogue wrapping' if n
            end
          end
        end
        if uranium_fmod && section[1] == 'RGSS Linker' &&
           src.include?('Win32API.new("RGSS Linker.dll","RGSSLinker_Initialize","p","i")') &&
           src.include?('def load_module(module_filename, module_function)')
          patched=windows_only_script(patched)
          rules << 'Uranium Windows-only RGSS audio linker'
        elsif uranium_fmod && section[1] == 'F-mod main script'
          n = uranium_native_audio_source(patched)
          rules << 'Uranium use MKXP native audio backend' if n != patched
          patched = n
        end
        if defined?(::Encoding) &&
           src =~ /^class StringInput[ \t]*\r?$/ && src.include?('Marshal.neverload=true')
          # Ruby 1.8 String#[] returned an integer byte; Ruby 3 returns
          # a String. Item and map data expect the original numeric bytes.
          get_byte = /(^[ \t]*def getc\r?\n[^\r\n]+\r?\n[ \t]*ch = )@string\[@pos\](?=\r?$)/
          if src.scan(get_byte).length == 1
            n = patched.sub!(get_byte, '\1@string.getbyte(@pos)')
            rules << 'Legacy packed game reader expects integer bytes' if n
          end
        end
        if modern_uranium_cjk && section[1] == 'BITMAP EXPORT' &&
           src.include?("RtlMoveMemory = Win32API.new('kernel32', 'RtlMoveMemory', 'ppi', 'i')") &&
           src.include?('def last_row_address')
          aliases = /^([ \t]+alias[ \t]+(getbyte|setbyte|bytesize)[ \t]+(?:\[\]=?|\bsize))(?=\r?$)/
          if src.scan(aliases).size == 3
            patched.gsub!(aliases) { $1 + ' unless method_defined?(:' + $2 + ')' }
            rules << 'Uranium preserve native String byte methods'
          end
        end
        if modern_uranium_cjk && section[1] == '* PSystem_Utilities' &&
           src.include?('def  pbIsJsonString(str)')
          # Keep rejecting C1 controls, not the individual UTF-8 bytes
          # that also occur in ordinary Korean and other multibyte text.
          json = /^([ \t]*stringLiterals=\/"[^\/\r\n]*)\\x7f-\\x9f(?=\]\*"\/)/
          if src.scan(json).length == 1
            n = patched.sub!(json) { $1 + '\u007f-\u009f' }
            rules << 'Uranium Unicode JSON string range' if n
          end
        end
        if (modern_uranium_cjk || loose_uranium) && section[1] == 'Intl_Messages'
          n = uranium_message_source(patched)
          rules << 'Uranium native localization archive reader' if n != patched
          patched = n
        end
        if (modern_uranium_cjk || loose_uranium) && src.include?('def pbLoadMessages(file)')
          load = /^([ \t]*)return MessageTypes\.loadMessageFile\(file\)(?=\r?$)/
          if src.scan(load).length == 1
            n = patched.sub!(load, '\1return BananaScriptCompat.audit_language(file) { |path| MessageTypes.loadMessageFile(path) }')
            rules << 'Uranium selected language diagnostics' if n
          end
        end
        if korean_uranium && src.include?('GlobalSettings.rxdata')
          lang = /(^|[^\w.:])pbLoadMessages\([ \t]*(LANGUAGES\[\$[A-Za-z_]\w*\.language\]\[1\])[ \t]*\)(?=[ \t]+rescue[ \t]+nil\b)/
          n=patched.gsub!(lang, '\1BananaScriptCompat.audit_language(\2) { |banana_locale_path| pbLoadMessages(banana_locale_path) }')
          rules << 'report rescued Uranium localization errors' if n
        end
        if infinity_korean && section[1] == 'Intl_Messages' &&
           src.include?('class Messages') && src.include?('def pbLoadMessages(file)') &&
           src.include?('def loadMessageFile(filename)')
          loader = /^([ \t]*)Kernel\.pbRgssOpen\(filename,"rb"\)\{\|f\|[ \t]*(\r?\n)([ \t]*)@messages=Marshal\.load\(f\)/
          if src.scan(loader).length == 1
            n=patched.sub!(loader) do
              call, sep, body = $1, $2, $3
              call + 'filename = "Korean/messages.dat" if filename == "Data/../Korean/messages.dat"' + sep +
                call + 'pbRgssOpen(filename,"rb"){|f|' + sep +
                body + '@messages=BananaScriptCompat.infinity_message_table(filename, Marshal.load(f))'
            end
            rules << 'Infinity native message loader and UTF-8 tables' if n
          end
        end
        if infinity_message_offsets
          n = infinity_battle_window_source(section[1], patched)
          rules << 'Infinity stable battle bitmap text offset' if n != patched
          patched = n
        end
        if infinity_message_offsets && section[1] == 'PScreen_Options'
          n = preserve_options_bitmap_offset_source(patched)
          rules << 'preserve authored text offset when resizing options bitmap' if n != patched
          patched = n
        end
        if section[1] == 'PField_Weather' || section[1] == 'FieldWeather'
          n = light_weather_source(patched)
          rules << 'lighter map weather particles' if n != patched
          patched = n
        end
        if ['OverworldShadows','Marin Footsteps'].include?(section[1])
          n = light_map_sprite_effect_source(patched)
          rules << 'skip optional map shadow or footprint sprites' if n != patched
          patched = n
        end
        if legacy_trainer_definitions
          n = essentials_trainer_source(section[1], patched)
          rules << 'Essentials private trainer encounter callbacks' if n != patched
          patched = n
        end
        if section[1] == 'DrawText'
          n = formatted_hangul_baseline_source(patched)
          rules << 'Essentials Korean glyph baseline' if n != patched
          patched = n
        end
        if legacy_evolution_definition
          n = legacy_evolution_call_source(section[1], patched)
          rules << 'Essentials private evolution callback' if n != patched
          patched = n
        end
        if particle_compat
          shape = src.include?('def separate') ? 'hangul' : 'Messages'
          josa = infinity_josa_source(shape, patched)
          if josa != patched
            patched = josa
            rules << 'Legacy Korean particle callback compatibility'
          end
        end
        fonts = legacy_font_installer_source(patched)
        if fonts != patched
          rules << 'skip legacy Windows font installation only when required fonts are loaded'
          patched = fonts
        end
        if infinity_fonts && section[1] == 'PScreen_Load' && src.include?('module FontInstaller') &&
           src.include?('AddFontResource') && src.include?("system('Game')") && src.include?('def pbStartLoadScreen')
          installer = /^[ \t]*def self\.install[ \t]*\r?$(?:\n|$)/
          if src.scan(installer).length == 1
            n=patched.sub!(installer) do |header|
              header + "    return if BananaScriptCompat.infinity_uses_bundled_fonts?\n"
            end
            rules << 'bypass Infinity Windows font installer when native fonts are present' if n
          end
        end
        if src.include?('mog_anti_lag')
          n=patched.gsub!(/^([ \t]*)self\.visible = @character\.can_update(?=[ \t]*(?:#|$))/, '\\1self.visible = !!@character.can_update')
          rules << 'MOG visible boolean' if n
        end
        if src.include?('Galv_Map_Popups')
          n=patched.gsub!(/^([ \t]*[\w@.$]+\.font\.shadow[ \t]*=[ \t]*)([01])(?=[ \t]*(?:#|$))/) {|match| $1+($2=='0' ? 'false' : 'true')}
          rules << 'Galv font shadow boolean' if n
        end
        if src.include?('CAO_SP (cacao service pack) 2012.10.04') && src.include?('def convert_escape_characters(text)')
          n=patched.gsub!(/^([ \t]*)result = text\.to_s\.clone(?=[ \t]*(?:#|$))/, '\\1result = text.to_s.dup')
          rules << 'CAO mutable text copy' if n
        end
        if !rules.empty?
          section[3]=patched
          total+=rules.size
          puts "[MKXP compat] section=#{index} rules=#{rules.join(', ')}"
        end
      rescue StandardError => e
        warn("[MKXP compat] section=#{index} skipped: #{e.class}: #{e.message}")
      end
    end
    puts "[MKXP compat] Applied #{total} targeted fixes"
  end
  LIGHT_TEXT_LAYER_OFFSETS = {
    'pbDrawShadowText' => [[2,0],[0,2],[2,2]],
    'pbDrawOutlineText' => [[-2,-2],[0,-2],[2,-2],[-2,0],[2,0],[-2,2],[0,2],[2,2]]
  }
  LIGHT_TEXT_FORMATTED_SHADOW = [[2,0],[0,2],[2,2]]
  LIGHT_TEXT_FORMATTED_OUTLINE = [[0,0],[0,1],[0,2],[1,0],[1,2],[2,0],[2,1],[2,2]]

  def self.light_text_offset(axis, amount)
    axis + (amount == 0 ? '' : amount > 0 ? "+#{amount}" : amount.to_s)
  end

  def self.light_text_calls(pos, x, y, tail)
    pos.map { |xy| "bitmap.draw_text(#{light_text_offset(x, xy[0])},#{light_text_offset(y, xy[1])},#{tail})" }
  end

  def self.light_text_edge_color(shadow, foreground)
    return shadow unless defined?(Color) && foreground.is_a?(Color) && shadow.is_a?(Color)
    # Preserve the game's palette unless bright lettering has no usable contrast.
    lum = (foreground.red * 299 + foreground.green * 587 + foreground.blue * 114) / 1000
    shade = (shadow.red * 299 + shadow.green * 587 + shadow.blue * 114) / 1000
    if lum >= 160 && (lum - shade < 100 || shadow.alpha < 96)
      return Color.new(24, 24, 24, foreground.alpha)
    end
    shadow
  end

  # A single symmetric, one-pixel contour; nothing offset down/right.
  LIGHT_TEXT_EDGE = [[-1,0],[1,0],[0,-1],[0,1]].freeze
  def self.light_text_edge(bitmap,x,y,w,h,text,edge,foreground,*align)
    bitmap.font.color = light_text_edge_color(edge,foreground)
    LIGHT_TEXT_EDGE.each { |dx,dy| bitmap.draw_text(x+dx,y+dy,w,h,text,*align) }
  end

  # Rewrite only verified stock Essentials effect sequences.
  def self.light_text_helpers(src)
    names = /pbDrawShadowText|pbDrawOutlineText|renderLineBrokenChunksWithShadow|drawSingleFormattedChar/
    return src unless src =~ /^def (?:#{names})\(/
    src.gsub(/^def (#{names})\([^\r\n]+\)\r?\n(?:(?!^def ).)*?^end[ \t]*(?=\r?$)/m) do |body|
      name = $1
      if LIGHT_TEXT_LAYER_OFFSETS.has_key?(name)
        layer = /^([ \t]*)if shadowColor\r?\n([ \t]*bitmap\.font\.color[ \t]*=[ \t]*shadowColor\r?\n)((?:[ \t]*bitmap\.draw_text\([^\r\n]+\)\r?\n)+)\1end(?=\r?$)/
        expected = light_text_calls(LIGHT_TEXT_LAYER_OFFSETS[name], 'x', 'y', 'width,height,string,align').join
        match = layer.match(body)
        foreground = /if baseColor\r?\n[ \t]*bitmap\.font\.color[ \t]*=[ \t]*baseColor\r?\n[ \t]*bitmap\.draw_text\(x,\s*y,\s*width,\s*height,\s*string,\s*align\)/
        if match && match[3].gsub(/\s+/, '') == expected && foreground.match(body)
          # The shadow-only helper deliberately passes nil foreground. Retain a
          # visible single text layer rather than dropping that text entirely.
          body.sub(layer) do
            indent, color, draws = $1, $2, $3
            eol = color[-2,2] == "\r\n" ? "\r\n" : "\n"
            # A label authored only in the effect color still needs a foreground.
            effect = name == 'pbDrawOutlineText' ?
              "  if baseColor; BananaScriptCompat.light_text_edge(bitmap,x,y,width,height,string,shadowColor,baseColor,align); else; bitmap.font.color = shadowColor; bitmap.draw_text(x,y,width,height,string,align); end" :
              "  if !baseColor; bitmap.font.color = shadowColor; bitmap.draw_text(x,y,width,height,string,align); end"
            indent + "if shadowColor" + eol + indent + effect + eol +
              eol * draws.scan(/\n/).size + indent + "end"
          end
        else
          body
        end
      elsif name == 'renderLineBrokenChunksWithShadow'
        layer = /^[ \t]*bitmap\.font\.color[ \t]*=[ \t]*shadowColor\r?\n((?:[ \t]*bitmap\.draw_text\([^\r\n]+\)\r?\n)+)(?=[ \t]*bitmap\.font\.color[ \t]*=[ \t]*baseColor\r?\n[ \t]*bitmap\.draw_text\(textx,\s*texty,\s*width\s*\+\s*2,\s*height,\s*text\))/
        match = layer.match(body)
        expected = light_text_calls(LIGHT_TEXT_FORMATTED_SHADOW, 'textx', 'texty', 'width+2,height,text').join
        if match && match[1].gsub(/\s+/, '') == expected
          body.sub(layer) do |old|
            old.gsub(/[^\r\n]/, '') # Shadow-only text has no authored outline.
          end
        else
          body
        end
      elsif name == 'drawSingleFormattedChar'
        layer = /^[ \t]*if ch\[9\][ \t]*# shadow\r?\n([ \t]*bitmap\.font\.color[ \t]*=[ \t]*ch\[9\]\r?\n)(.*?)(?=^[ \t]*bitmap\.font\.color[ \t]*=[ \t]*ch\[8\][ \t]*(?:if[^\r\n]+)?\r?$)/m
        match = layer.match(body)
        draw = /^[ \t]*bitmap\.draw_text\([^\r\n]+\)\r?\n/
        if match && body.gsub(/[ \t]/,'').include?('bitmap.draw_text(ch[1]+offset,ch[2]+offset,ch[3],ch[4],ch[0])') &&
           match[2].scan(draw).map { |line| line.gsub(/\s+/, '') } ==
            light_text_calls(LIGHT_TEXT_FORMATTED_OUTLINE, 'ch[1]', 'ch[2]', 'ch[3]+2,ch[4],ch[0]') +
            light_text_calls(LIGHT_TEXT_FORMATTED_OUTLINE.map { |xy| [xy[0]*2, xy[1]*2] }, 'ch[1]', 'ch[2]', 'ch[3]+4,ch[4],ch[0]') +
            light_text_calls(LIGHT_TEXT_FORMATTED_SHADOW, 'ch[1]', 'ch[2]', 'ch[3]+2,ch[4],ch[0]')
          body.sub(layer) do |old|
            lines = old.lines.to_a
            pad = lines.first[/\A[ \t]*/]
            eol = lines.first.include?("\r\n") ? "\r\n" : "\n"
            last = lines.last =~ /^[ \t]*if bitmap\.font\.color != ch\[8\][ \t]*\r?$/ ? lines.pop : ''
            pad + "if ch[9] && (ch[16]&3)!=0; offset = (ch[16]&1)!=0 ? 1 : 2; BananaScriptCompat.light_text_edge(bitmap,ch[1]+offset,ch[2]+offset,ch[3],ch[4],ch[0],ch[9],ch[8]); end" +
              eol * lines.size + last
          end
        else
          body
        end
      else
        body
      end
    end
  end

  def self.light_text_external_source(src, path)
    return src unless path == 'Scripts/DrawText.rb' || path == 'Scripts/SpriteWindow.rb'
    patched = light_text_helpers(src)
    puts "[MKXP compat] Thin-outline Essentials text: #{path}" if patched != src
    patched
  rescue StandardError
    src
  end

  def self.light_text_external_loader(src)
    hook = /^([ \t]*)eval\(code,[ \t]*nil,[ \t]*file\)(?=[ \t]*\r?$)/
    return src unless src.include?('def loadScript(file)') && src.scan(hook).size == 1
    src.sub(hook, '\1eval(BananaScriptCompat.light_text_external_source(code, file), nil, file)')
  end

  def self.light_text_scripts
    return unless defined?($RGSS_SCRIPTS) && $RGSS_SCRIPTS.is_a?(Array)
    $RGSS_SCRIPTS.each do |section|
      next unless section.is_a?(Array) && section[3].is_a?(String)
      src = section[3]
      if ['DrawText', 'SpriteWindow'].include?(section[1])
        patched = light_text_helpers(src)
        puts "[MKXP compat] Thin-outline Essentials text: #{section[1]}" if patched != src
        section[3] = patched
      end
      if src.include?('Scripts/Reborn/Bootstrap.rb') && src.include?('File.read("Scripts/ScriptLoader.rb")') &&
         !src.include?('BananaScriptCompat.reborn_script_loader_source(')
        section[3] = section[3].sub('File.read("Scripts/ScriptLoader.rb")') do |call|
          'BananaScriptCompat.light_text_external_loader(' + call + ')'
        end
      end
    end
  end

  # Session-local datagrams from the lower screen. Feed the same Input.gets
  # stream the game uses for physical-keyboard Unicode text. Confirmation and
  # deletion are released on a separate Input.update than pending text,
  # because many name scenes check Enter before reading Input.gets.
  def self.install_touch_keyboard
    fd=ENV['BANANA_MKXP_TEXT_FD']
    return unless fd && fd =~ /\A[0-9]{1,6}\z/ && fd.to_i>=3
    return unless defined?(Input) && Input.respond_to?(:gets) && Input.respond_to?(:update)
    singleton=class << Input; self; end
    return if Input.respond_to?(:banana_panel_poll_text)
    io=IO.new(fd.to_i, 'r')
    Input.instance_variable_set(:@banana_panel_io,io)
    singleton.class_eval do
      alias_method :banana_panel_native_gets, :gets
      alias_method :banana_panel_native_update, :update
      def banana_panel_poll_text
        @banana_panel_key=nil
        return unless @banana_panel_io
        active=!respond_to?(:text_input) || text_input
        unless active
          @banana_panel_text=nil
          @banana_panel_after=nil
        end
        if active && @banana_panel_after
          if !@banana_panel_text || @banana_panel_text.empty?
            @banana_panel_key=@banana_panel_after
            @banana_panel_after=nil
          end
          return
        end
        return if active && @banana_panel_text && @banana_panel_text.bytesize>=96
        8.times do
          break unless IO.select([@banana_panel_io],nil,nil,0)
          packet=@banana_panel_io.read_nonblock(16)
          break if !packet || packet.empty?
          next unless active
          action=packet[0,1]
          next unless ['T','R','B'].include?(action)
          part=packet[1,packet.bytesize-1]
          if part.respond_to?(:force_encoding)
            part.force_encoding('UTF-8')
            next unless part.valid_encoding?
          end
          @banana_panel_text ||= part[0,0]
          @banana_panel_text += part
          if action!='T'
            if @banana_panel_text.empty?
              @banana_panel_key=action
            else
              @banana_panel_after=action
            end
            break
          end
        end
      rescue Errno::EAGAIN, Errno::EINTR
        nil
      rescue EOFError, IOError, SystemCallError
        @banana_panel_io=nil
        @banana_panel_after=nil
        @banana_panel_text=nil
      end
      def update(*args)
        result=banana_panel_native_update(*args)
        banana_panel_poll_text
        result
      end
      def gets(*args)
        native=banana_panel_native_gets(*args)
        panel=@banana_panel_text
        @banana_panel_text=nil
        return native if !panel || panel.empty?
        return panel if !native || native.empty?
        native+panel
      end
      def banana_panel_key?(key)
        name=@banana_panel_key=='R' ? 'RETURN' : @banana_panel_key=='B' ? 'BACKSPACE' : nil
        return false unless name
        return true if key==name.to_sym || key==('KEY_'+name).to_sym
        constant='KEY_'+name
        Input.const_defined?(constant) && key==Input.const_get(constant)
      end
    end
    [:triggerex?,:repeatex?,:pressex?].each do |method|
      next unless Input.respond_to?(method)
      original=("banana_panel_native_"+method.to_s).to_sym
      singleton.class_eval do
        alias_method original,method
        define_method(method) {|key,*args| banana_panel_key?(key) || send(original,key,*args)}
      end
    end
    puts '[MKXP compat] Lower-screen keyboard connected'
  rescue IOError, SystemCallError, ArgumentError
    nil
  end

  def self.disable_writer(klass, writer)
    return unless klass.method_defined?(writer)
    original=("banana_original_"+writer.to_s).to_sym
    return if klass.method_defined?(original)
    klass.class_eval do
      alias_method original,writer
      define_method(writer) {|value| send(original,false)}
    end
  end
  def self.light_fonts
    return unless defined?(Font)
    singleton=class << Font; self; end
    [:shadow,:outline].each do |attr|
      writer=(attr.to_s+"=").to_sym
      default_writer=("default_"+attr.to_s+"=").to_sym
      disable_writer(Font,writer)
      disable_writer(singleton,default_writer)
      Font.send(default_writer,false) if Font.respond_to?(default_writer)
    end
    puts '[MKXP compat] Lightweight font effects enabled'
  end
end
BananaScriptCompat.ensure_utf8_encoding_constant
BananaScriptCompat.install_touch_keyboard
unless ENV['BANANA_MKXP_SCRIPT_PATCHES']=='off'
  BananaScriptCompat.prepare_reborn_battle_data
  BananaScriptCompat.patch_scripts
end
if ENV['BANANA_MKXP_FONT_EFFECTS']=='lightweight'
  BananaScriptCompat.light_fonts
  BananaScriptCompat.light_text_scripts
end
