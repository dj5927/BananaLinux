# encoding: UTF-8
# Linux implementations of the four read/convert exports used by Uranium.
# Decode real pixels with SDL_image; never load or execute the Windows DLL.
module BananaMkxpGif
  HELPER = '/usr/libexec/banana/banana-mkxp-gif'
  MAX_BYTES = 32 * 1024 * 1024
  @results = {}
  @next_result = 0

  def self.byte_length(string)
    string.respond_to?(:bytesize) ? string.bytesize : string.size
  end

  # The oldest embedded Ruby and relocated Ruby 3.1 need no stdlib here.
  def self.with_scratch
    key = File.open('/dev/urandom', 'rb') { |io| io.read(16) }.unpack('H*').first
    dir = File.join(Dir.pwd, ".banana-mkxp-gif-#{key}")
    created = false
    Dir.mkdir(dir, 0700)
    created = true
    yield dir
  ensure
    if created
      Dir.entries(dir).each do |name|
        next if name == '.' || name == '..'
        File.unlink(File.join(dir, name))
      end
      Dir.rmdir(dir)
    end
  end

  def self.convert(source, bytes, filename_prefix)
    # Uranium provides a basename even when the original asset had a path.
    # Use the engine's private runtime directory as selected by the caller.
    prefix = filename_prefix.to_s
    return 0 if prefix.empty? || prefix == '.' || prefix == '..' ||
                prefix =~ /[\/\\\x00]/
    return 0 unless File.executable?(HELPER)
    published = []
    complete = false
    with_scratch do |tmp|
      if bytes
        return 0 unless source.is_a?(String) && bytes > 0 && bytes <= MAX_BYTES &&
                        bytes <= byte_length(source)
        path = File.join(tmp, 'input.gif')
        data = source.respond_to?(:byteslice) ? source.byteslice(0, bytes) : source[0, bytes]
        File.open(path, 'wb') { |io| io.write(data) }
      else
        path = File.expand_path(source.to_s.tr('\\', '/'))
        return 0 unless File.file?(path) && File.size(path) <= MAX_BYTES
      end
      return 0 unless system(HELPER, path, tmp)
      delays = []
      total_cs = 0
      File.foreach(File.join(tmp, 'frames.tsv')) do |line|
        frame, delay = line.chomp.split("\t", 2)
        index = delays.length
        return 0 unless frame == '%05d.png' % index && delay =~ /\A\d+\z/
        output = "#{prefix}#{index}.png"
        File.open(output, File::WRONLY | File::CREAT | File::EXCL, 0600) do |io|
          published << output
          File.open(File.join(tmp, frame), 'rb') do |png|
            while chunk = png.read(64 * 1024)
              io.write(chunk)
            end
          end
        end
        # Uranium indexes frame start times in centiseconds, then stores total.
        delays << total_cs
        total_cs += [delay.to_i / 10, 1].max
      end
      return 0 if delays.empty?
      @next_result += 1
      @results[@next_result] = (delays << total_cs).pack('V*')
      complete = true
      @next_result
    end
  rescue IOError, SystemCallError, ArgumentError => e
    warn("[MKXP] GIF conversion failed (#{e.class})")
    0
  ensure
    published.each { |path| File.unlink(path) rescue nil } if published && !complete
  end

  def self.invoke(fn, args)
    case fn
    when 'giftopngfiles'
      convert(args[0], nil, args[1])
    when 'giftopngfilesinmemory'
      convert(args[0], args[1].to_i, args[2])
    when 'copydatastring'
      result = @results[args[0].to_i]
      return 0 unless result
      take = args[2].to_i
      return byte_length(result) if take == 0
      dst = args[1]
      return 0 unless dst.is_a?(String) && take > 0 && !dst.frozen?
      take = [take, byte_length(result)].min
      return 0 if byte_length(dst) < take
      BananaWin32.write(dst, result[0, take]) ? take : 0
    when 'freedatastring'
      @results.delete(args[0].to_i)
      nil
    end
  end
end
