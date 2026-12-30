{
  description = "Bears dev environment (backend: uv/python, frontend: pnpm/node, audio: ffmpeg/chromaprint)";

  inputs = {
    nixpkgs.url = "github:NixOS/nixpkgs/nixos-unstable";
  };

  outputs = { self, nixpkgs }:
    let
      system = "x86_64-linux";
      pkgs = nixpkgs.legacyPackages.${system};
    in
    {
      devShells.${system}.default = pkgs.mkShell {
        packages = with pkgs; [
          python312
          uv
          nodejs_22
          pnpm
          ffmpeg
          chromaprint # provides fpcalc, needed by pyacoustid
          deno # the JavaScript runtime yt-dlp (with yt-dlp-ejs) needs for YouTube
          sqlite
          jq
          gitleaks # secrets in staged changes (.githooks/pre-commit)
          gh # the issue tracker is GitHub Issues (docs/agents/issue-tracker.md, scripts/issues)
          ruff # nixpkgs build: the pip wheel `uv run ruff` installs can't run on NixOS
        ];

        shellHook = ''
          export BEARS_DEV_SHELL=1
          # Compiled Python wheels (greenlet, uvloop, ...) are built against glibc/libstdc++
          # and expect them on the normal system loader path, which NixOS doesn't provide by
          # default. Point the loader at nixpkgs' copies instead of patching each wheel.
          export LD_LIBRARY_PATH="${pkgs.stdenv.cc.cc.lib}/lib:${pkgs.zlib}/lib:$LD_LIBRARY_PATH"
          # Browser smoke check (scripts/smoke-check). The `playwright` Python package (a uv dev
          # dependency) gets its browsers from nixpkgs, and runs its driver on nixpkgs' node,
          # since the node binary in the wheel can't run on NixOS. Its pyproject.toml pin must
          # equal the version nixpkgs pairs with this driver; the smoke check enforces that.
          export BEARS_DEV_PLAYWRIGHT_VERSION="${pkgs.python312Packages.playwright.version}"
          export PLAYWRIGHT_BROWSERS_PATH="${pkgs.playwright-driver.browsers-chromium}"
          export PLAYWRIGHT_NODEJS_PATH="${pkgs.nodejs_22}/bin/node"
          export PLAYWRIGHT_SKIP_VALIDATE_HOST_REQUIREMENTS=true
          # oxlint's type-aware lint runs npm's tsgolint (the version oxlint-tsgolint pins, in
          # step with oxlint). Since 7.1 it's dynamically linked, which NixOS can't start, so
          # oxlint gets a wrapper that starts it through nixpkgs' loader instead.
          export BEARS_DEV_LOADER="${pkgs.stdenv.cc.bintools.dynamicLinker}"
          export OXLINT_TSGOLINT_PATH="$(git rev-parse --show-toplevel 2>/dev/null || pwd)/frontend/scripts/tsgolint"
        '';
      };
    };
}
