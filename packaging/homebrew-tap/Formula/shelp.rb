class Shelp < Formula
  desc "Turn plain-English requests into shell commands with a tiny local model"
  homepage "https://github.com/Kanai2003/shelp"
  url "https://github.com/Kanai2003/shelp/releases/download/v0.1.0/shelp-macos-arm64.tar.gz"
  version "0.1.0"
  sha256 "REPLACE_WITH_TARBALL_SHA256"
  license any_of: ["MIT", "Apache-2.0"]

  livecheck do
    url :stable
    strategy :github_latest
  end

  depends_on arch: :arm64
  depends_on :macos

  # The default model (Gemma 3 270M fine-tune). Gemma Terms of Use apply to it.
  resource "model-g270" do
    url "https://github.com/Kanai2003/shelp/releases/download/models-v1/shelp-g270.gguf"
    sha256 "a59c757baed03253872a34f4a840e381da97bd40dd941c2fd0a8dd31c97675b2"
  end

  def install
    bin.install "bin/shelp"
    resource("model-g270").stage do
      (share/"shelp/models").install "shelp-g270.gguf"
    end
    doc.install Dir["share/doc/shelp/*"]
  end

  def caveats
    <<~EOS
      To put suggested commands on your prompt line (never run automatically),
      enable the shell hook:
        echo 'eval "$(shelp init zsh)"' >> ~/.zshrc
      (bash: echo 'eval "$(shelp init bash)"' >> ~/.bashrc), then open a new terminal and try:
        shelp what is my ip address

      shelp v1 and its models are a preview: always read a command before you run it.

      The bundled model shelp-g270 is a fine-tune of Gemma 3 270M.
      Gemma is provided under and subject to the Gemma Terms of Use
      found at ai.google.dev/gemma/terms

      Optional smaller model (s135, SmolLM2-135M fine-tune, Apache-2.0):
        mkdir -p ~/.local/share/shelp/models
        curl -fL -o ~/.local/share/shelp/models/shelp-s135.gguf \\
          https://github.com/Kanai2003/shelp/releases/download/models-v1/shelp-s135.gguf
        shelp --model s135 what is my ip address
    EOS
  end

  test do
    assert_match version.to_s, shell_output("#{bin}/shelp --version")
    model = share/"shelp/models/shelp-g270.gguf"
    assert_path_exists model
    # `shelp models` lists each model with its path when installed; no inference here.
    output = shell_output("#{bin}/shelp models")
    assert_match "g270", output
    assert_match model.realpath.to_s, output
  end
end
