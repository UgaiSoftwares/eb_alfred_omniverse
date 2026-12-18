# Derived food slices

The sliced-food models use geometry from the previously selected whole-food assets. The lettuce mesh was separated into connected components and a genuine curved outer leaf selected. Tomato, bread, apple and potato were clipped between two planes through their original surface meshes, interpolating the source UVs and normals at the new edges. The planar sections were closed with textured geometry. Each USD represents a typical central portion, fitted to the benchmark's authored slice dimensions and instantiated once per logical piece. The cut geometry is prepared offline; slicing does not simulate material fracture.

## Geometry and exterior materials

| Model | Original asset | License |
|---|---|---|
| Lettuce | [Grab3D lettuce](../grab3d_lettuce/README.md) | CC0 1.0 |
| Tomato | [NVIDIA SimReady food_produce_tomato_a01](https://huggingface.co/datasets/nvidia/simready-assets/tree/c87614185fef57102b9c9dc1d44b5fa7a2a5d844/food_produce_tomato_a01) | CC BY 4.0 |
| Bread | [NVIDIA SimReady food_prepared_bread_multigrain_a01](https://huggingface.co/datasets/nvidia/simready-assets/tree/c87614185fef57102b9c9dc1d44b5fa7a2a5d844/food_prepared_bread_multigrain_a01) | CC BY 4.0 |
| Apple | [NVIDIA SimReady food_produce_apple_b01](https://huggingface.co/datasets/nvidia/simready-assets/tree/c87614185fef57102b9c9dc1d44b5fa7a2a5d844/food_produce_apple_b01) | CC BY 4.0 |
| Potato | [NVIDIA SimReady food_produce_potato_a01](https://huggingface.co/datasets/nvidia/simready-assets/tree/c87614185fef57102b9c9dc1d44b5fa7a2a5d844/food_produce_potato_a01) | CC BY 4.0 |

NVIDIA assets and adapted copies of their geometry and maps are credited to NVIDIA SimReady Assets, revision `c87614185fef57102b9c9dc1d44b5fa7a2a5d844`, under [Creative Commons Attribution 4.0](https://creativecommons.org/licenses/by/4.0/). The source color/normal textures were resized to at most 1024 pixels on their long side and roughness extracted from the ORM map. Original lettuce textures were extracted from the CC0 USDZ. The derived assets are self-contained, including when external asset packs are unavailable.

## Cut-face photographs

The source photographs were cropped to remove the surrounding background and mapped to the cut surface. All four photographs are CC0.

| Texture | Photograph | Author |
|---|---|---|
| tomato_cut.jpg | [Cross section of Cherry Nebula tomato 2017 G](https://commons.wikimedia.org/wiki/File:Cross_section_of_Cherry_Nebula_tomato_2017_G.jpg) | Fructibus |
| bread_cut.jpg | [Two slices of Kingsmill bread](https://commons.wikimedia.org/wiki/File:Two_slices_of_Kingsmill_bread.jpg) | Mx. Granger |
| apple_cut.jpg | [EverCrisp cross-section](https://commons.wikimedia.org/wiki/File:EverCrisp_cross-section.jpg) | AllTheUsernamesAreInUse |
| potato_cut.jpg | [Kartoffelknolle Musica aufgeschnitten](https://commons.wikimedia.org/wiki/File:Kartoffelknolle_Musica_aufgeschnitten.jpg) | Rhetos |

No external photograph is used for the lettuce leaf; it retains the original Grab3D UVs and materials.
