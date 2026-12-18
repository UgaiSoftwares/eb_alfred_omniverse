# Reference inventory and layout refinement assets

The category directories identify the published source models, their license, and the SHA-256 of the original USDZ. Models from NVIDIA SimReady Central are stored under `nvidia/`, with source license files.

## Adapted components

| Runtime file | Published geometry / modification |
|---|---|
| `BathroomShelfClean.usdc` | Grab3D laundry-room shelf; retained the cabinet panels and removed decorative objects and basket. |
| `DrawerUnitClean.usdc` | Grab3D drawer unit, already bundled under `../grab3d_drawer_unit/`; removed the fixed lower drawer fronts and top drawer. The existing `../drawer.usda` provides the separate sliding trays. |
| `Painting.usdc`, `Poster.usdc` | Grab3D [wall-art](WallArt/README.md); retained the central artwork, omitting its frame for the poster. Original texture coordinates and material are retained. |
| `ShowerDoor.usdc`, `ShowerGlass.usdc`, `ShowerCabinBody.usda` | Grab3D [shower-cabin](ShowerCabin/README.md); separated the hinged door, fixed side panel, and enclosure body. |
| `FourBurnerRange.usda` | Grab3D [oven](FourBurnerRange/README.md); orientation adjusted so the front faces the agent. The four hotplates and control knobs are represented by logical component records linked to this source mesh. |
| `Window.usda` | Grab3D [window](Window/README.md); installed over reference-derived rectangular wall apertures. |
| `Door.usda`, `DoorFrame.usda` | Grab3D [door](Door/README.md); orientation adjusted to the wall plane. The frame-only variant deactivates the door leaf. |
| `LaundryLid.usda` | Grab3D [laundry-sorting hamper trio](LaundryLid/README.md); retained the lid as a separate component. |

All of the Grab3D models listed above are CC0 1.0. Source asset geometry is fitted to scene dimensions in the backend.

`SinkLight.usda` retains the lamp head of the existing [Grab3D desk lamp](../fallback/grab3d_desk_lamp/README.md) (CC0 1.0). The base and arm mesh prims are deactivated, preserving the original mesh and material. The model is fitted to the measured horizontal light fixture of the two FloorLamp records in FloorPlan412.

`FourBurnerCooktop.usdc` retains the upper cooktop surface of the existing Grab3D FourBurnerRange mesh, including the four burner shapes and original material/UV assignments; the oven body below the cooktop is removed. Logical burner supports share the existing cooktop mesh.

[CoupeGlass](CoupeGlass/README.md) retains one transparent stemmed glass from Grab3D's CC0 champagne glass tower, removing its contents and the other glasses.
