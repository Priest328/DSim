# External content dependencies

The integrated working installation has 863 Content files (13,135,795,672 bytes) outside Git, including EuropeanHornbeam meshes/materials/textures and other original project content. `external_content_inventory.csv` records paths and sizes, not an integrity hash or redistribution licence.

These existing files are preserved on disk. They are not uploaded automatically: several packages exceed GitHub's regular-file size limit and are external asset dependencies. Restore the required original content packages at the same `/Game/...` paths before loading L_TestMap or running geometry tests. Use the existing integrated installation or obtain the source assets through their original distribution; verify applicable asset access/redistribution terms before packaging for another institution.

Keep the Git versions of `Content/Maps` and `Content/Blueprints`. `IntegrationVariants/` contains historical map/BuiltData alternatives and is local backup material, not the release map. A fresh code clone without these dependencies is not a complete runtime environment.
