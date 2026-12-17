# Bundled fallback models

These USD entry points provide visual geometry for the authored EB-ALFRED scenes when one or more NVIDIA asset packs are unavailable. Each Grab3D package is stored with the original model page, CC0 license link, and SHA-256 of the USDZ. The marble bust comes from the Smithsonian American Art Museum collection.

The scene adapter fits the models to the benchmark poses and proxy dimensions. The refrigerator and microwave preserve their original articulated door meshes. The toilet uses the tank and lid of the published model, with placement directed to that lid. The renderer uses the designated elements of the cutlery, dish sponge, towel, and sink sources for single-item props. Several wrappers hide supplied decorations, flames, or lids so the benchmark can present its own items and state.

| Source | Contents |
| --- | --- |
| [Grab3D CC0 catalog](https://grab3d.com/developers/) | Furniture, appliances, fixtures, tableware, food, and household props |
| [Smithsonian bust via Mint](https://mint.gg/free-3d-models/classical-marble-portrait-bust) | A marble portrait bust converted from GLB to USD |
| [Grab3D Kitchen Sink](https://grab3d.com/models/furniture/kitchen-sink/) | The sink basin entry point reuses the source USDZ under the parent props directory |
