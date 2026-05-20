{
  description = "Pi tmux agent controller";

  inputs = {
    nixpkgs.url = "github:nixos/nixpkgs/nixpkgs-unstable";
    llm-agents.url = "github:numtide/llm-agents.nix";
    flake-utils.url = "github:numtide/flake-utils";
  };

  outputs = { self, nixpkgs, flake-utils, llm-agents }:
    flake-utils.lib.eachDefaultSystem (system:
      let
        pkgs = import nixpkgs { inherit system; };
        python = pkgs.python313;
        hivemindApp = python.pkgs.buildPythonApplication {
          pname = "hivemind";
          version = "0.1.0";
          src = builtins.path {
            path = ./.;
            name = "hivemind-src";
            filter = path: _type:
              let
                base = builtins.baseNameOf path;
              in base != ".git" && base != ".pi-agent" && base != ".hivemind" && base != "result";
          };
          format = "pyproject";

          propagatedBuildInputs = [
            python.pkgs.setproctitle
            python.pkgs.pyte
          ];

          nativeBuildInputs = [
            pkgs.makeWrapper
            python.pkgs.setuptools
            python.pkgs.wheel
          ];

          postInstall = ''
            wrapProgram "$out/bin/hivemind" \
              --prefix PATH : ${pkgs.lib.makeBinPath [ pkgs.tmux ]}
          '';
        };

        devPython = python.withPackages (ps: [
          ps.setproctitle
          ps.pyte
        ]);
      in {
        packages.default = hivemindApp;
        packages.hivemind = hivemindApp;

        apps.default = {
          type = "app";
          program = "${hivemindApp}/bin/hivemind";
        };

        devShells.default = pkgs.mkShell {
          packages = [
            devPython
            pkgs.tmux
            pkgs.nodejs_24
            pkgs.typescript
            (pkgs.writeShellScriptBin "pi-vanilla" ''
              #!/usr/bin/env sh
              unset PI_CODING_AGENT_DIR
              command pi "$@"
            '')
          ];

          shellHook = ''
            export PI_CODING_AGENT_DIR="$PWD/.pi-agent"

            mkdir -p "$PI_CODING_AGENT_DIR"

            if command -v pi >/dev/null 2>&1; then
              echo "HiveMind shell ready: python $(python --version), pi $(pi --version), tmux $(tmux -V)"
            else
              echo "HiveMind shell ready: python $(python --version), tmux $(tmux -V), pi not found on PATH"
            fi
          '';
        };
      });
}
