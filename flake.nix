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
          sqlite
          ruff # nixpkgs build: the pip wheel `uv run ruff` installs can't run on NixOS
        ];

        shellHook = ''
          export BEARS_DEV_SHELL=1
          # Compiled Python wheels (greenlet, uvloop, ...) are built against glibc/libstdc++
          # and expect them on the normal system loader path, which NixOS doesn't provide by
          # default. Point the loader at nixpkgs' copies instead of patching each wheel.
          export LD_LIBRARY_PATH="${pkgs.stdenv.cc.cc.lib}/lib:${pkgs.zlib}/lib:$LD_LIBRARY_PATH"
        '';
      };
    };
}
