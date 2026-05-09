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
        tools = pkgs.symlinkJoin {
          name = "tools";
          paths = [ pkgs.nodejs_24 pkgs.typescript pkgs.pi ];
        };
      in {
        packages.default = tools;

        devShells.default = pkgs.mkShell {
          packages = [ tools ];

          shellHook = ''
            export PI_CODING_AGENT_DIR="$PWD/.pi-agent"

            mkdir -p "$PI_CODING_AGENT_DIR"

            echo "Pi tabbed agent shell ready: node $(node --version), tsc $(tsc --version), pi $(pi --version)"
          '';
        };
      });
}
