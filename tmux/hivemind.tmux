# HiveMind tmux bindings
# prefix + h opens the HiveMind table.
bind-key -T prefix h switch-client -T hivemind

# HiveMind table: one keystroke after prefix + h.
bind-key -T hivemind h run-shell -b "sh -lc 'hm() { if command -v hivemind >/dev/null 2>&1; then hivemind \"$@\"; else nix run /home/dono/Desktop/prog/HiveMind -- \"$@\"; fi; }; hm tmux toggle; hm ctl hints'"
bind-key -T hivemind n run-shell -b "sh -lc 'hm() { if command -v hivemind >/dev/null 2>&1; then hivemind \"$@\"; else nix run /home/dono/Desktop/prog/HiveMind -- \"$@\"; fi; }; hm ctl new'"
bind-key -T hivemind x run-shell -b "sh -lc 'hm() { if command -v hivemind >/dev/null 2>&1; then hivemind \"$@\"; else nix run /home/dono/Desktop/prog/HiveMind -- \"$@\"; fi; }; hm ctl delete'"
bind-key -T hivemind , run-shell -b "sh -lc 'hm() { if command -v hivemind >/dev/null 2>&1; then hivemind \"$@\"; else nix run /home/dono/Desktop/prog/HiveMind -- \"$@\"; fi; }; hm ctl prev'"
bind-key -T hivemind . run-shell -b "sh -lc 'hm() { if command -v hivemind >/dev/null 2>&1; then hivemind \"$@\"; else nix run /home/dono/Desktop/prog/HiveMind -- \"$@\"; fi; }; hm ctl next'"
bind-key -T hivemind 1 run-shell -b "sh -lc 'hm() { if command -v hivemind >/dev/null 2>&1; then hivemind \"$@\"; else nix run /home/dono/Desktop/prog/HiveMind -- \"$@\"; fi; }; hm ctl select 0'"
bind-key -T hivemind 2 run-shell -b "sh -lc 'hm() { if command -v hivemind >/dev/null 2>&1; then hivemind \"$@\"; else nix run /home/dono/Desktop/prog/HiveMind -- \"$@\"; fi; }; hm ctl select 1'"
bind-key -T hivemind 3 run-shell -b "sh -lc 'hm() { if command -v hivemind >/dev/null 2>&1; then hivemind \"$@\"; else nix run /home/dono/Desktop/prog/HiveMind -- \"$@\"; fi; }; hm ctl select 2'"
bind-key -T hivemind 4 run-shell -b "sh -lc 'hm() { if command -v hivemind >/dev/null 2>&1; then hivemind \"$@\"; else nix run /home/dono/Desktop/prog/HiveMind -- \"$@\"; fi; }; hm ctl select 3'"
bind-key -T hivemind 5 run-shell -b "sh -lc 'hm() { if command -v hivemind >/dev/null 2>&1; then hivemind \"$@\"; else nix run /home/dono/Desktop/prog/HiveMind -- \"$@\"; fi; }; hm ctl select 4'"
bind-key -T hivemind 6 run-shell -b "sh -lc 'hm() { if command -v hivemind >/dev/null 2>&1; then hivemind \"$@\"; else nix run /home/dono/Desktop/prog/HiveMind -- \"$@\"; fi; }; hm ctl select 5'"
bind-key -T hivemind 7 run-shell -b "sh -lc 'hm() { if command -v hivemind >/dev/null 2>&1; then hivemind \"$@\"; else nix run /home/dono/Desktop/prog/HiveMind -- \"$@\"; fi; }; hm ctl select 6'"
bind-key -T hivemind 8 run-shell -b "sh -lc 'hm() { if command -v hivemind >/dev/null 2>&1; then hivemind \"$@\"; else nix run /home/dono/Desktop/prog/HiveMind -- \"$@\"; fi; }; hm ctl select 7'"
bind-key -T hivemind 9 run-shell -b "sh -lc 'hm() { if command -v hivemind >/dev/null 2>&1; then hivemind \"$@\"; else nix run /home/dono/Desktop/prog/HiveMind -- \"$@\"; fi; }; hm ctl select 8'"
bind-key -T hivemind ? run-shell -b "sh -lc 'hm() { if command -v hivemind >/dev/null 2>&1; then hivemind \"$@\"; else nix run /home/dono/Desktop/prog/HiveMind -- \"$@\"; fi; }; hm ctl hints'"
bind-key -T hivemind m run-shell -b "sh -lc 'hm() { if command -v hivemind >/dev/null 2>&1; then hivemind \"$@\"; else nix run /home/dono/Desktop/prog/HiveMind -- \"$@\"; fi; }; hm ctl music-toggle'"
bind-key -T hivemind s run-shell -b "sh -lc 'hm() { if command -v hivemind >/dev/null 2>&1; then hivemind \"$@\"; else nix run /home/dono/Desktop/prog/HiveMind -- \"$@\"; fi; }; hm ctl music-stop'"
bind-key -T hivemind M run-shell -b "sh -lc 'hm() { if command -v hivemind >/dev/null 2>&1; then hivemind \"$@\"; else nix run /home/dono/Desktop/prog/HiveMind -- \"$@\"; fi; }; hm ctl mute-toggle'"
bind-key -T hivemind Escape switch-client -T prefix
bind-key -T hivemind q switch-client -T prefix
