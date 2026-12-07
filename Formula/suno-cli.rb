class SunoCli < Formula
  desc "Zero-dependency CLI for Suno's official MCP API (OAuth 2.1 + PKCE)"
  homepage "https://github.com/Ouyang-Yu/suno-cli"
  url "https://github.com/Ouyang-Yu/suno-cli/archive/refs/tags/v0.1.0.tar.gz"
  sha256 "0000000000000000000000000000000000000000000000000000000000000000"
  license "MIT"
  head "https://github.com/Ouyang-Yu/suno-cli.git", branch: "main"

  depends_on "python@3.12"

  def install
    libexec.install "src/suno_mcp/cli.py"
    (bin/"suno-mcp").write <<~EOS
      #!/bin/bash
      exec "#{Formula["python@3.12"].opt_bin}/python3.12" "#{libexec}/cli.py" "$@"
    EOS
    bin.install_symlink "suno-mcp" => "suno-cli"
  end

  test do
    assert_match "0.1.0", shell_output("#{bin}/suno-mcp --version")
  end
end
