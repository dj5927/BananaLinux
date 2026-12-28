# encoding: UTF-8
# BananaOS handheld adaptation of the RPG-Maker-Player Win32 wrapper
# (Ancurio 2014, Splendide Imaginarius 2023-2024, CC0).
# Never change the KMS mode or inject host keyboard events.
module BananaWin32
  @logged = {}
  # Legacy Essentials probes for an installed Windows RTP through MiniRegistry.
  # BananaOS has no Windows registry; report absence so the game's normal
  # default and MKXP's mounted RTP handling still decide where to read assets.
  # Intercept only the three observed read-only functions, not the whole DLL.
  PORTABLE_GIF_API = ['giftopngfiles', 'giftopngfilesinmemory', 'copydatastring', 'freedatastring']
  PORTABLE_REGISTRY_API = %w(regopenkeyexa regqueryvalueexa regclosekey).freeze
  ROOT_KEYS = [0x80000000,0x80000001,0x80000002,0x80000003,0x80000004,0x80000005,0x80000006,0x80000007,0x80000050,0x80000060].freeze
  REGISTRY_NOT_FOUND = 2
  REGISTRY_INVALID_HANDLE = 6

  def self.portable_registry(fn, args)
    key = args[0]
    return REGISTRY_INVALID_HANDLE unless key.is_a?(Integer) && ROOT_KEYS.include?(key & 0xffffffff)
    # There are no subkey handles to close. A predefined key can be closed
    # as a no-op, as the host has no actual registry resources.
    return 0 if fn == 'regclosekey'
    REGISTRY_NOT_FOUND
  end
  def self.note(dll, fn)
    key = dll + ':' + fn
    return if @logged[key]
    @logged[key] = true
    warn("[Win32API] unsupported #{key}; returning 0")
  end
  def self.write(buf, data)
    return false unless buf.is_a?(String)
    limit=buf.respond_to?(:bytesize) ? buf.bytesize : buf.size
    i=0
    data.each_byte do |b|
      break if i>=limit
      if buf.respond_to?(:setbyte)
        buf.setbyte(i,b)
      else
        buf[i]=b
      end
      i+=1
    end
    true
  end
  def self.dimension(axis)
    m = axis==0 ? :display_width : :display_height
    n = Graphics.respond_to?(m) ? Graphics.send(m) : 0
    n.to_i>0 ? n : (axis==0 ? Graphics.width : Graphics.height)
  end
  PAD = {0x25=>:LEFT,0x26=>:UP,0x27=>:RIGHT,0x28=>:DOWN,0x0d=>:C,0x1b=>:B,0x20=>:C}
  # Windows virtual keys to SDL physical scancodes (US OEM positions).
  # Keep this translation in the Win32 shim, not the native gamepad bindings.
  SCAN = {
    0x08=>42,0x09=>43,0x0d=>40,0x14=>57,0x1b=>41,0x20=>44,
    0x21=>75,0x22=>78,0x23=>77,0x24=>74,0x25=>80,0x26=>82,
    0x27=>79,0x28=>81,0x2c=>70,0x2d=>73,0x2e=>76,0x30=>39,
    0x60=>98,0x6a=>85,0x6b=>87,0x6d=>86,0x6e=>99,0x6f=>84,
    0x90=>83,0x91=>71,0xa0=>225,0xa1=>229,0xa2=>224,0xa3=>228,
    0xa4=>226,0xa5=>230,0xba=>51,0xbb=>46,0xbc=>54,0xbd=>45,
    0xbe=>55,0xbf=>56,0xc0=>53,0xdb=>47,0xdc=>49,0xdd=>48,0xde=>52
  }.freeze
  def self.active(value)
    value && value!=0
  end
  # A game may replace Input.press? with a Win32 GetKeyState wrapper.
  # Keep the original MKXP binding and its button values for that game only.
  def self.retain_native_rpg_pad!
    return if @native_pad_press
    return unless defined?(::Input) && ::Input.respond_to?(:press?)
    @native_pad_press = ::Input.method(:press?)
    @native_pad_keys = {}
    PAD.values.uniq.each do |key|
      @native_pad_keys[key] = ::Input.const_get(key.to_s) if ::Input.const_defined?(key.to_s)
    end
  end
  def self.pressed(vk, states=nil, buttons=nil, axes=nil)
    scan=SCAN[vk]
    scan=vk-65+4 if vk>=65 && vk<=90
    scan=vk-0x31+30 if vk>=0x31 && vk<=0x39
    scan=vk-0x61+89 if vk>=0x61 && vk<=0x69
    scan=vk-0x70+58 if vk>=0x70 && vk<=0x7b
    states ||= Input.respond_to?(:raw_key_states) ? Input.raw_key_states : []
    val=scan && states[scan]
    return true if active(val)
    if vk==0x10 || vk==0x11 || vk==0x12
      sc={0x10=>[225,229],0x11=>[224,228],0x12=>[226,230]}[vk]
      return true if sc.any?{|i| active(states[i])}
    end
    key=PAD[vk]
    # Reference mapping for Eternal Senia only; not global game remapping.
    if ENV['BANANA_MKXP_SENIA']=='1'
      if Input.const_defined?('Controller')
        controller=Input.const_get('Controller')
        buttons ||= controller.respond_to?(:raw_button_states) ? controller.raw_button_states : []
        axes ||= controller.respond_to?(:raw_axes) ? controller.raw_axes : []
        # SDL controller indices: X=2, right shoulder=10, right trigger axis=5.
        return true if vk==0x43 && active(buttons[2])
        return true if vk==0x45 && active(buttons[10])
        return true if vk==0x52 && axes[5].to_f>0.5
      end
      key={0x43=>:A,0x45=>:R}[vk] || key
    end
    return false unless key
    if @native_pad_press && @native_pad_keys.key?(key)
      return !!@native_pad_press.call(@native_pad_keys[key])
    end
    key=Input.const_get(key.to_s) if Input.const_defined?(key.to_s)
    !!Input.press?(key)
  rescue StandardError
    false
  end
  # Scalar Win32 profile APIs used by portable RGSS plugins. Limit writes to
  # regular INI files inside the running project; never interpret a drive or
  # network path, follow a link, or delete existing entries on nil arguments.
  def self.ini_path(name)
    return nil unless name.is_a?(String) && !name.include?("\0")
    path = name.tr('\\','/')
    path = path[2..-1] while path[0,2] == './'
    return nil if path =~ /[:\r\n]/ || path[0,1] == '/'
    parts = path.split('/',-1)
    return nil if parts.empty? || parts.any? { |part| part.empty? || part == '.' || part == '..' }
    return nil unless parts[-1] =~ /\.ini\z/i
    result = Dir.pwd
    parts.each_with_index do |part,index|
      entries = Dir.entries(result)
      if !entries.include?(part)
        matches = entries.select { |entry| entry.downcase == part.downcase }
        return nil if matches.length > 1 || (matches.empty? && index != parts.length-1)
        part = matches[0] unless matches.empty?
      end
      result = File.join(result,part)
      return nil if File.symlink?(result)
    end
    result
  end

  def self.ini_token(value, kind)
    return nil unless value.is_a?(String) && value !~ /[\x00\r\n]/
    return nil if kind == :section && (value.empty? || value =~ /[\[\]]/)
    return nil if kind == :key && (value.empty? || value =~ /\A[ \t]*[;#\[]|=/)
    value.respond_to?(:force_encoding) ? value.dup.force_encoding('ASCII-8BIT') : value
  end

  def self.ini_rows(path)
    return [] unless path && File.file?(path)
    raise IOError, 'INI too large' if File.size(path) > 1024*1024
    data = File.open(path,'rb') { |f| f.read(1024*1024+1) }
    raise IOError, 'non-ANSI INI' if data.size > 1024*1024 || data.include?("\0")
    rows = []
    data.each_line { |line| rows << line }
    rows
  end

  def self.ini_location(rows, section, key)
    active = false
    found_section = false
    insert = nil
    rows.each_with_index do |line,i|
      header = /\A[ \t]*\[([^\]\r\n]+)\]/.match(line)
      if header
        insert = i if active && !insert
        active = header[1].strip.downcase == section.downcase
        found_section ||= active
      elsif active
        match = /\A([ \t]*[^=;#\s][^=\r\n]*?)=(.*?)(\r?\n)?\z/.match(line)
        return [i,match,nil] if match && match[1].strip.downcase == key.downcase
      end
    end
    [nil,nil,insert || (found_section ? rows.length : nil)]
  end

  def self.ini_string(path,section,key,default,buf,size)
    return 0 unless buf.is_a?(String)
    size = [size.to_i,buf.size].min
    return 0 if size <= 0
    rows = ini_rows(path)
    if section && key
      section, key = ini_token(section,:section), ini_token(key,:key)
      match = section && key && ini_location(rows,section,key)[1]
      value = match ? match[2].strip : default.to_s
      value = value.dup.force_encoding('ASCII-8BIT') if value.respond_to?(:force_encoding)
      value = value.strip
      if value.size >= 2 && ["'",'"'].include?(value[0,1]) && value[0,1] == value[-1,1]
        value = value[1,value.size-2]
      end
      copy = value[0,size-1]
      return write(buf,copy+"\0") ? copy.size : 0
    end
    return 0 unless size >= 2
    section = ini_token(section,:section) if section
    names = []
    seen = {}
    active = false
    rows.each do |line|
      name = nil
      header = /\A[ \t]*\[([^\]\r\n]+)\]/.match(line)
      if header
        active = section && header[1].strip.downcase == section.downcase
        name = header[1].strip unless section
      else
        name = nil
        if active && line =~ /\A[ \t]*([^=;#\s][^=\r\n]*?)=/
          name = $1.strip
        end
      end
      if name && !seen[name.downcase]
        names << name
        seen[name.downcase] = true
      end
    end
    joined = names.join("\0")
    copy = joined[0,size-2]
    return 0 unless write(buf,copy+"\0\0")
    copy.size < joined.size ? size-2 : (names.empty? ? 0 : copy.size+1)
  rescue IOError, SystemCallError, ArgumentError
    0
  end

  def self.ini_number(section,key,default,name)
    path = ini_path(name)
    section, key = ini_token(section,:section), ini_token(key,:key)
    return default.to_i unless path && section && key
    match = ini_location(ini_rows(path),section,key)[1]
    return default.to_i unless match
    value = match[2].strip
    # Preserve valid zero and integer prefixes; missing/malformed numbers
    # use the caller's configured fallback instead of silently becoming 0.
    if value =~ /\A[+-]?0x/i
      return default.to_i unless value =~ /\A[+-]?0x[0-9a-f]/i
      return value.to_i(16)
    end
    return default.to_i unless value =~ /\A[+-]?[0-9]/
    value.to_i
  rescue IOError, SystemCallError, ArgumentError
    default.to_i
  end

  def self.ini_write(section,key,value,name)
    path = ini_path(name)
    section, key, value = ini_token(section,:section), ini_token(key,:key), ini_token(value,:value)
    return 0 unless path && section && key && value
    return 0 if File.exist?(path) && !File.file?(path)
    rows = ini_rows(path)
    line, match, insert = ini_location(rows,section,key)
    ending = rows.any? { |row| row[-2,2] == "\r\n" } ? "\r\n" : "\n"
    if line
      rows[line] = match[1] + '=' + value + (match[3] || '')
    else
      offset = insert || rows.length
      addition = []
      if offset > 0 && rows[offset-1][-1,1] != "\n"
        rows[offset-1] += ending
      end
      addition << ('[' + section + ']' + ending) unless insert
      addition << (key + '=' + value + ending)
      rows[offset,0] = addition
    end
    content = rows.join
    return 0 if content.size > 1024*1024
    temp = File.join(File.dirname(path),'.mkxp-ini-' + Process.pid.to_s + '-' + rand(0x40000000).to_s)
    owned = false
    File.open(temp, File::WRONLY|File::CREAT|File::EXCL, 0600) do |f|
      owned = true
      f.binmode
      f.write(content)
      f.flush
      f.fsync
    end
    File.chmod(File.stat(path).mode & 0777,temp) if File.file?(path)
    File.rename(temp,path)
    owned = false
    1
  rescue IOError, SystemCallError, ArgumentError
    0
  ensure
    begin
      File.unlink(temp) if owned && temp && File.file?(temp)
    rescue SystemCallError
      # The original file has not been replaced when writing fails.
    end
  end

  def self.invoke(dll, fn, a)
    f=fn.downcase
    case dll
    when 'gif'
      return BananaMkxpGif.invoke(f, a)
    when 'advapi32'
      return portable_registry(f,a) if PORTABLE_REGISTRY_API.include?(f)
    when 'user32'
      case f
      when 'getsystemmetrics'
        return dimension(a[0].to_i) if [0,1].include?(a[0].to_i)
        return 0
      when 'getwindowrect','getclientrect'
        return write(a[1],[0,0,Graphics.width,Graphics.height].pack('l4')) ? 1 : 0
      when 'findwindow','findwindowa','findwindoww','findwindowex','findwindowexa','findwindowexw','getforegroundwindow','getactivewindow','getdesktopwindow','getdc'
        return 42
      when 'setwindowlong','setwindowlonga','setwindowlongw','setwindowlongptr','setwindowlongptra','setwindowlongptrw','getwindowlong','getwindowlonga','getwindowlongw'
        return 0
      when 'setwindowpos','movewindow','showwindow','updatewindow','setforegroundwindow','releasedc','fillrect','screentoclient','clienttoscreen','iswindow','iswindowvisible','adjustwindowrect','adjustwindowrectex','setcursorpos'
        return 1
      when 'keybd_event','showcursor','setcursor','changedisplaysettings','changedisplaysettingsa','changedisplaysettingsw'
        return 0
      when 'systemparametersinfo','systemparametersinfoa','systemparametersinfow'
        return write(a[2],[0,0,dimension(0),dimension(1)].pack('l4')) ? 1 : 0 if a[0].to_i==0x30
        return 0
      when 'getasynckeystate','getkeystate'
        return pressed(a[0].to_i) ? 0x8000 : 0
      when 'getkeyboardstate'
        states=Input.respond_to?(:raw_key_states) ? Input.raw_key_states : []
        controller=Input.const_defined?('Controller') ? Input.const_get('Controller') : nil
        buttons=controller && controller.respond_to?(:raw_button_states) ? controller.raw_button_states : []
        axes=controller && controller.respond_to?(:raw_axes) ? controller.raw_axes : []
        return write(a[0],(0..255).map{|vk| pressed(vk,states,buttons,axes) ? 128 : 0}.pack('C*')) ? 1 : 0
      when 'getcursorpos'
        return write(a[0],[Input.respond_to?(:mouse_x) ? Input.mouse_x : 0,Input.respond_to?(:mouse_y) ? Input.mouse_y : 0].pack('l2')) ? 1 : 0
      when 'getwindowtextlength','getwindowtextlengtha'
        return 11
      when 'getwindowtext','getwindowtexta'
        s='RGSS Player'[0,[a[2].to_i-1,0].max]
        return write(a[1],s+"\0") ? s.size : 0
      end
    when 'kernel32'
      case f
      when 'gettickcount','gettickcount64','timegettime'
        return ((Time.now.to_f*1000).to_i & 0xffffffff)
      when 'getcurrentprocessid'
        return Process.pid
      when 'rtlzeromemory'
        return 0 unless a[0].is_a?(String)
        write(a[0],"\0"*[[a[1].to_i,a[0].size,0x100000].min,0].max)
        return 0
      when 'getprivateprofileint','getprivateprofileinta'
        return ini_number(*a)
      when 'writeprivateprofilestring','writeprivateprofilestringa'
        return ini_write(*a)
      when 'getprivateprofilestring','getprivateprofilestringa'
        section,key,default,buf,size,path=a
        local_path = ini_path(path)
        return ini_string(local_path,section,key,default,buf,size) if local_path
        value=default.to_s
        begin
          current=nil
          File.foreach(path.to_s.tr('\\','/')) do |line|
            if line.strip =~ /^\[(.*)\]$/
              current=$1
            elsif current==section && line =~ /^([^=]+)=(.*)$/ && $1.strip==key
              value=$2.strip; break
            end
          end
        rescue StandardError
        end
        value=value[0,[size.to_i-1,0].max]
        return write(buf,value+"\0") ? value.size : 0
      end
    when 'gdi32'
      return 1 if ['createsolidbrush','deleteobject'].include?(f)
    when 'winmm'
      return (Time.now.to_f*1000).to_i & 0xffffffff if f=='timegettime'
    end
    note(dll,fn)
    0
  end
end
if defined?(Win32API)
  class Win32API
    unless method_defined?(:banana_native_call)
      alias_method :banana_native_initialize,:initialize
      alias_method :banana_native_call,:call
      def initialize(dll,fn,*args)
        name=dll.to_s.tr('\\','/').split('/')[-1].to_s.downcase.sub(/\.dll$/,'')
        function=fn.to_s
        if name=='gif' && BananaWin32::PORTABLE_GIF_API.include?(function.downcase)
          require File.join(File.dirname(__FILE__), 'banana-gif')
          @banana_dll=name; @banana_fn=function
        elsif ['user32','kernel32','gdi32','winmm'].include?(name) ||
           (name=='advapi32' && BananaWin32::PORTABLE_REGISTRY_API.include?(function.downcase))
          @banana_dll=name; @banana_fn=function
        else
          banana_native_initialize(dll,fn,*args)
        end
      end
      def call(*args)
        return banana_native_call(*args) unless @banana_dll
        BananaWin32.invoke(@banana_dll,@banana_fn,args)
      end
      alias_method :Call,:call
    end
  end
  puts '[MKXP] Banana Win32 compatibility loaded'
end
