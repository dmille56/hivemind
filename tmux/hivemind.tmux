# prefix + h opens the HiveMind table.
bind-key -T prefix h switch-client -T hivemind

# HiveMind table: one keystroke after prefix + h.
bind-key -T hivemind h run-shell -b "hivemind tmux toggle"
bind-key -T hivemind n run-shell -b "hivemind ctl new"
bind-key -T hivemind x run-shell -b "hivemind ctl delete"
bind-key -T hivemind , run-shell -b "hivemind ctl prev"
bind-key -T hivemind . run-shell -b "hivemind ctl next"
bind-key -T hivemind 1 run-shell -b "hivemind ctl select 0"
bind-key -T hivemind 2 run-shell -b "hivemind ctl select 1"
bind-key -T hivemind 3 run-shell -b "hivemind ctl select 2"
bind-key -T hivemind 4 run-shell -b "hivemind ctl select 3"
bind-key -T hivemind 5 run-shell -b "hivemind ctl select 4"
bind-key -T hivemind 6 run-shell -b "hivemind ctl select 5"
bind-key -T hivemind 7 run-shell -b "hivemind ctl select 6"
bind-key -T hivemind 8 run-shell -b "hivemind ctl select 7"
bind-key -T hivemind 9 run-shell -b "hivemind ctl select 8"
bind-key -T hivemind ? run-shell -b "hivemind ctl state"
bind-key -T hivemind Escape switch-client -T prefix
bind-key -T hivemind q switch-client -T prefix
