# Notice

`Unturned Map Editor MCP` is an unofficial tool. It is not affiliated with, endorsed by, or
supported by Smartly Dressed Games.

Unturned and its content belong to Smartly Dressed Games. This repository
contains no game code, no game assets, no extracted bundles and no map data.
At runtime it reads the Unturned installation that the user already owns
(`Maps/`, `Bundles/`). Generated map files reference asset GUIDs from that
installation; anyone opening those maps needs the same game and mods.

The level file formats here were reconstructed from the files the game writes.
The open-source `jlucaso1/unturned-godot` project (MIT) was used as a reference
for several readers (`River`, `LevelObjects`, `LevelTrees`, `LevelPlayers`,
`Landscape`); its licence and attribution are respected. No code is copied
verbatim.

Do not use this project to bypass anti-cheat systems, to redistribute game
content, or to publish maps containing assets you do not have the right to
distribute.
