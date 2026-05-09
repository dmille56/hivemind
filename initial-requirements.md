Help me implement this project:

This project is called HiveMind.  It is an extension for Tmux and Pi coding agent.  It allows orchestrating Pi coding agents through using a Tmux sidebar.

Requirements:
1. Tabs in the top of the sidebar.  Each tab should show a title and an indicator.  Indicator should show if it is busy,idle,new,stale,requesting permissions,etc.  There will need to be integration with PI so that when there is a stage change it is sent to the tmux plugin.
2. Keybindings... Used for showing/hiding sidebar, cycling tabs, switching tabs, creating a new tab, deleting the current tab, etc.
3. In the bottom of the sidebar there should be a rectangle which plays a looped milli animation.
4. When a tab is created, selected, deleted, or it finishes running, it should play the appropriate sound.
5. There should be different profiles of agents with there own sounds, milli animation, etc.
6. There should also be an option to play background music files.

Technologies used and their documentation URLs (for investigation):
1. pi coding agent (https://github.com/earendil-works/pi/tree/main/packages/coding-agent)
2. tmux (https://github.com/earendil-works/pi/tree/main/packages/coding-agent)
3. milli (https://github.com/Amansingh-afk/milli)

Tech stack:
- Prefer python... use typescript when necessary for pi integrations
