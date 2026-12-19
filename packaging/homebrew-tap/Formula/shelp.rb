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

  # The default model shelp:g270-v2 (Gemma 3 270M LoRA fine-tune). Gemma Terms of Use apply to it.
  resource "model-g270-v2" do
    url "https://huggingface.co/Kanai2003/shelp/resolve/main/shelp-g270-v2/shelp-g270-v2.gguf"
    sha256 "c9823074a2cfe7e4300a1660577277521fba2e702408ccf18c9232ab04a521b9"
  end

  def install
    bin.install "bin/shelp"
    resource("model-g270-v2").stage do
      (share/"shelp/models").install "shelp-g270-v2.gguf"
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

      shelp and its models are a preview: always read a command before you run it.

      The bundled model shelp-g270-v2 is a fine-tune of Gemma 3 270M.
      Gemma is provided under and subject to the Gemma Terms of Use
      found at ai.google.dev/gemma/terms

      Optional smaller model (s135, SmolLM2-135M fine-tune, Apache-2.0):
        mkdir -p ~/.local/share/shelp/models
        curl -fL -o ~/.local/share/shelp/models/shelp-s135.gguf \\
          https://huggingface.co/Kanai2003/shelp/resolve/main/shelp-s135/shelp-s135.gguf
        shelp --model s135 what is my ip address
      The v1 model works the same way (shelp-g270/shelp-g270.gguf, --model g270).
      Make one the default with model = "s135" in ~/.config/shelp/config.toml.
    EOS
  end

  test do
    assert_match version.to_s, shell_output("#{bin}/shelp --version")
    model = share/"shelp/models/shelp-g270-v2.gguf"
    assert_path_exists model
    # `shelp models` lists each model with its path when installed; no inference here.
    output = shell_output("#{bin}/shelp models")
    assert_match "g270-v2", output
    assert_match model.realpath.to_s, output
  end
end
