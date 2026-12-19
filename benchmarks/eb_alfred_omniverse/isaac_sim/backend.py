"""Isaac Sim 5.1 USD and RGB adapter for authored indoor scenes."""

from math import cos, hypot, radians, sin, tan
from pathlib import Path
from time import monotonic

from .central_assets import ALTERNATE_MODELS, MODELS, model_path, model_source
from .scene import SCENE_DIRECTORY, sink_fixture


SIMREADY_PROPS = Path("Assets/simready_content/common_assets/props")
SIMREADY_MODELS = {
    "ArmChair": "armchair",
    "Bowl": "blackandbrassbowl_large",
    "DiningTable": "dellwood_diningtable",
    "Desk": "desk_01",
    "Dresser": "whitehome01",
    "Plate": "plate_large",
    "Spatula": "spatula_01",
    "Spoon": "spoon_small",
    "SideTable": "appleseed_endtable",
}

RESIDENTIAL_ASSETS = Path("Assets/ArchVis/Residential")
RESIDENTIAL_MODELS = {
    "Bed": Path("Furniture/Beds/Daybed.usd"),
    "Pillow": Path("Furniture/Sofas/Lemay/LemayBackPillow.usd"),
    "FloorLamp": Path("Lighting/Floor Lamps/FloorLamp.usd"),
    "Ottoman": Path("Furniture/Chairs/Bevo_Ottoman.usd"),
    "Statue": Path("Decor/Statues/MarbleBust01.usd"),
}

ROOM_PROPS = {
    "BathtubBasin": "bathtub",
    "CellPhone": "cell_phone",
    "CreditCard": "credit_card",
    "Drawer": "drawer",
    "HandTowelHolder": "hand_towel_holder_katorlegaz",
    "Watch": "wristwatch",
    "FloorLamp": "floor_lamp",
    "KeyChain": "key_chain",
    "Lettuce": "lettuce",
    "Newspaper": "newspaper",
    "Pillow": "pillow",
    "RemoteControl": "remote_control",
    "Safe": "office_safe",
    "TVStand": "tv_stand",
    "WateringCan": "watering_can",
    "BaseballBat": "baseball_bat",
    "CoffeeMachine": "coffee_machine",
    "Plunger": "plunger",
    "TennisRacket": "tennis_racket",
    "TissueBox": "tissue_box",
}

BUNDLED_CENTRAL_MODELS = {"Egg", "Glassbottle", "WineBottle", "PaperTowelRoll", "SaltShaker",
                          "PepperShaker", "ScrubBrush"}

REFERENCE_PROPS = {
    "AlarmClock", "BasketBall", "Blinds", "Boots", "Chair", "Kettle", "Laptop",
    "LaundryHamper", "LightSwitch", "ShowerCurtain", "ShowerHead", "TeddyBear",
    "Television", "Toaster", "HousePlant", "Mirror", "Window", "Curtains",
}

SLICED_PROPS = {
    "Apple": "apple_slice.usdc",
    "Bread": "bread_slice.usdc",
    "Lettuce": "lettuce_slice.usdc",
    "Tomato": "tomato_slice.usdc",
    "Potato": "potato_slice.usdc",
}

FALLBACK_PROPS = {
    "Apple": "apple", "ArmChair": "armchair", "Book": "book", "Bowl": "soup_bowl",
    "Box": "storage_box", "Bread": "bread_loaf", "ButterKnife": "knife", "Candle": "candle",
    "Cart": "medical_cart", "Cloth": "folded_towel.usdc", "CoffeeTable": "coffee_table",
    "Cup": "soda_cup", "Desk": "office_desk", "DeskLamp": "desk_lamp",
    "DiningTable": "dining_table", "DishSponge": "dish_sponge.usdc", "Dresser": "dresser",
    "Faucet": "faucet", "Fork": "fork", "Fridge": "refrigerator", "GarbageCan": "trash_can",
    "HandTowel": "folded_towel.usdc", "Knife": "knife", "Ladle": "ladle",
    "Microwave": "microwave", "Mug": "coffee_cup_saucer", "Ottoman": "pouf",
    "Pan": "frying_pan", "Pen": "pen", "Pencil": "pencil", "Plate": "dinner_plate",
    "Pot": "cooking_pot", "Potato": "potato", "Shelf": "bookshelf", "SideTable": "side_table",
    "SinkBasin": "sink_basin.usdc", "SoapBar": "soap_bar", "SoapBottle": "soap_dispenser",
    "Sofa": "sofa", "Spatula": "spatula", "Spoon": "spoon", "SprayBottle": "spray_bottle",
    "Statue": "marble_bust", "StoveBurner": "camping_stove",
    "ToiletPaperHanger": "toilet_paper_holder", "Tomato": "tomato", "Vase": "vase",
}


# The pinned appliance meshes are positioned around hinges in model space.
APPLIANCE_DOORS = {
    "Cabinet": (
        ("kitchen_cabinet_door_left", -82, ()),
        ("kitchen_cabinet_door_right", 82, ()),
    ),
    "Microwave": (
        ("door_01_obj_00", -78, ("door_glass_01_obj_00", "screen_01_obj_00")),
    ),
    "Fridge": (
        ("door_01_obj_00", 72, ("shutter_01_obj_00",)),
        ("door_02_obj_00", -72, ("screen_01_obj_00", "button_01_obj_00")),
    ),
    "Safe": (("office_safe_door", -82, ()),),
}
DOOR_ROOTS = {
    "Cabinet": "Orientation/Asset/kitchen_cabinet",
    "Safe": "Orientation/Asset/office_safe",
}
FALLBACK_DOORS = {
    "Fridge": ("refrigerator", (
        ("refrigerator_door_main", 82, ()), ("refrigerator_door_freezer", 82, ()),
    )),
    "Microwave": ("microwave", (("microwave_door", -82, ()),)),
}


class IsaacBackend:
    def __init__(self, resolution=500, gpu=2, simready_root=None, central_root=None,
                 residential_root=None):
        self.props_root = None
        if simready_root is not None:
            self.props_root = Path(simready_root).expanduser().resolve() / SIMREADY_PROPS
            if not self.props_root.is_dir():
                raise ValueError(f"SimReady Furniture & Misc props directory not found: {self.props_root}")
        self.central_root = Path(central_root).expanduser().resolve() if central_root else None
        if self.central_root is not None and not self.central_root.is_dir():
            raise ValueError(f"SimReady Central directory not found: {self.central_root}")
        self.residential_root = None
        if residential_root is not None:
            self.residential_root = Path(residential_root).expanduser().resolve() / RESIDENTIAL_ASSETS
            if not self.residential_root.is_dir():
                raise ValueError(f"NVIDIA Residential assets directory not found: {self.residential_root}")
        self.visual_assets = {}

        from isaacsim import SimulationApp

        self.app = SimulationApp({"headless": True, "active_gpu": gpu,
                                  "physics_gpu": gpu, "multi_gpu": False,
                                  "renderer": "RayTracedLighting"})
        try:
            import omni.usd
            import omni.replicator.core as rep
            from isaacsim.sensors.camera import Camera
            from isaacsim.core.version import get_version
            from pxr import Gf, Sdf, Usd, UsdGeom, UsdLux, UsdPhysics, UsdShade

            self.gf, self.geom, self.physics, self.sdf = Gf, UsdGeom, UsdPhysics, Sdf
            self.usd, self.shade, self.lux = Usd, UsdShade, UsdLux
            self.context = omni.usd.get_context()
            if not self.context.new_stage():
                raise RuntimeError("Cannot create the benchmark USD stage")
            self.stage = self.context.get_stage()
            UsdGeom.SetStageUpAxis(self.stage, UsdGeom.Tokens.z)
            UsdGeom.SetStageMetersPerUnit(self.stage, 1.0)
            self.camera = Camera("/World/HeadCamera", resolution=(resolution, resolution))
            prim = self.stage.GetPrimAtPath("/World/HeadCamera")
            camera_geom = UsdGeom.Camera(prim)
            camera_geom.CreateFocalLengthAttr(12)
            camera_geom.CreateHorizontalApertureAttr(24)
            camera_geom.CreateVerticalApertureAttr(24)
            camera_geom.CreateClippingRangeAttr((0.02, 30.0))
            self.camera_pose = UsdGeom.Xformable(prim).MakeMatrixXform()
            self.camera.initialize()
            self.resolution = resolution
            self.scene_asset = None
            self.room_bounds = None
            self.room_openings = ()
            self.supplemental_lights = ()
            self.camera_fov = 90.0
            self.rgb_needs_settling = False
            self.capture = rep.orchestrator
            core, prerelease, *_, build = get_version()
            self.version = core + (f"-{prerelease}" if prerelease else "") + (f"+{build}" if build else "")
            self.objects = {}
            self.lights = {}
            self.appliance_doors = {}
            self.object_shapes = {}
            self.visual_revision = 0
        except BaseException:
            self.app.close()
            raise

    def visual_reference(self, category, *, sliced=False, countertop_slab=False,
                         sink_fixture=None, cabinet_lower=False, visual_asset=None):
        if visual_asset:
            if visual_asset.startswith("central:"):
                name = visual_asset.removeprefix("central:")
                relative = model_path(name)
                if self.central_root is not None and (self.central_root / relative).is_file():
                    dataset, revision = model_source(name)
                    return self.central_root / relative, f"{dataset}@{revision}/{relative.as_posix()}"
                visual_asset = ALTERNATE_MODELS[name]
            relative = Path(visual_asset)
            return SCENE_DIRECTORY / relative, relative.as_posix()
        slice_model = SLICED_PROPS.get(category) if sliced else None
        if slice_model is not None:
            relative = Path("props", "derived_food_slices", slice_model)
            return SCENE_DIRECTORY / relative, relative.as_posix()
        if category == "Toilet":
            relative = Path("props/fallback/toilet.usda")
            return SCENE_DIRECTORY / relative, relative.as_posix()
        if category == "ToiletPaper":
            relative = Path("props/toilet_paper_roll.usdc")
            return SCENE_DIRECTORY / relative, relative.as_posix()
        if category == "SinkBasin" and sink_fixture:
            relative = Path("props", f"{sink_fixture}_sink_fixture.usdc")
            return SCENE_DIRECTORY / relative, relative.as_posix()
        if category == "Cabinet":
            filename = "tall_cabinet.usdc" if cabinet_lower else "kitchen_cabinet_clean.usdc"
            relative = Path("props", filename)
            return SCENE_DIRECTORY / relative, relative.as_posix()
        central_name = MODELS.get(category)
        if central_name and self.central_root is not None:
            relative = model_path(central_name)
            asset = self.central_root / relative
            if asset.is_file():
                dataset, revision = model_source(central_name)
                return asset, f"{dataset}@{revision}/{relative.as_posix()}"
        if category in BUNDLED_CENTRAL_MODELS:
            relative = Path("props/reference_inventory/nvidia") / model_path(central_name)
            return SCENE_DIRECTORY / relative, relative.as_posix()
        name = SIMREADY_MODELS.get(category)
        if name and self.props_root is not None:
            relative = Path(name, f"{name}.usd")
            asset = self.props_root / relative
            if asset.is_file():
                return asset, relative.as_posix()
        relative = RESIDENTIAL_MODELS.get(category)
        if relative is not None and self.residential_root is not None:
            asset = self.residential_root / relative
            if asset.is_file():
                return asset, f"NVIDIA Residential_NVD@10012/{(RESIDENTIAL_ASSETS / relative).as_posix()}"
        if category == "CD":
            relative = Path("props/compact_disc.usdc")
            return SCENE_DIRECTORY / relative, relative.as_posix()
        if category == "Bed":
            relative = Path("props/bed_fallback.usdc")
            return SCENE_DIRECTORY / relative, relative.as_posix()
        if category == "CounterTop":
            model = "countertop_slab" if countertop_slab else "countertop_cabinet"
            relative = Path("props", f"{model}.usdc")
            return SCENE_DIRECTORY / relative, relative.as_posix()
        if category in REFERENCE_PROPS:
            relative = Path("props/reference_inventory", f"{category}.usda")
            return SCENE_DIRECTORY / relative, relative.as_posix()
        if name := ROOM_PROPS.get(category):
            relative = Path("props", f"{name}.usda")
            return SCENE_DIRECTORY / relative, relative.as_posix()
        if name := FALLBACK_PROPS.get(category):
            filename = name if name.endswith(".usdc") else f"{name}.usda"
            relative = Path("props/fallback", filename)
            return SCENE_DIRECTORY / relative, relative.as_posix()
        return None

    def bind_texture_material(self, fit, model, texture):
        # Use a published or recolored albedo with a USD Preview Surface.
        prims = list(self.usd.PrimRange(model))
        uv_name = "st"
        for prim in prims:
            if prim.IsA(self.geom.Mesh):
                uv_sets = [item.GetPrimvarName() for item in self.geom.PrimvarsAPI(prim).GetPrimvars()
                           if item.GetTypeName() == self.sdf.ValueTypeNames.TexCoord2fArray]
                if uv_sets:
                    uv_name = uv_sets[0]
                    break
        materials = [prim for prim in prims if prim.IsA(self.shade.Material)]
        for material_prim in materials:
            material_prim.SetActive(False)

        path = fit.GetPath().AppendChild("TextureMaterial")
        material = self.shade.Material.Define(self.stage, path)
        surface = self.shade.Shader.Define(self.stage, path.AppendChild("Surface"))
        surface.CreateIdAttr("UsdPreviewSurface")
        surface.CreateInput("roughness", self.sdf.ValueTypeNames.Float).Set(0.42)
        uv = self.shade.Shader.Define(self.stage, path.AppendChild("UV"))
        uv.CreateIdAttr("UsdPrimvarReader_float2")
        uv.CreateInput("varname", self.sdf.ValueTypeNames.String).Set(uv_name)
        uv_output = uv.CreateOutput("result", self.sdf.ValueTypeNames.Float2)
        albedo = self.shade.Shader.Define(self.stage, path.AppendChild("Albedo"))
        albedo.CreateIdAttr("UsdUVTexture")
        albedo.CreateInput("file", self.sdf.ValueTypeNames.Asset).Set(self.sdf.AssetPath(str(texture)))
        albedo.CreateInput("sourceColorSpace", self.sdf.ValueTypeNames.Token).Set("sRGB")
        albedo.CreateInput("st", self.sdf.ValueTypeNames.Float2).ConnectToSource(uv_output)
        color = albedo.CreateOutput("rgb", self.sdf.ValueTypeNames.Float3)
        surface.CreateInput("diffuseColor", self.sdf.ValueTypeNames.Color3f).ConnectToSource(color)
        material.CreateSurfaceOutput().ConnectToSource(
            surface.CreateOutput("surface", self.sdf.ValueTypeNames.Token)
        )
        self.shade.MaterialBindingAPI.Apply(model).Bind(
            material, self.shade.Tokens.strongerThanDescendants
        )

    def strip_visual_physics(self, model):
        # Remove the source schemas on the benchmark's anonymous stage, including
        # schemas inherited from the asset's instance prototypes.
        schemas = (self.physics.RigidBodyAPI, self.physics.CollisionAPI,
                   self.physics.MeshCollisionAPI, self.physics.MassAPI,
                   self.physics.ArticulationRootAPI)
        pending = [model]
        while pending:
            prim = pending.pop()
            if prim.IsInstance():
                prim.SetInstanceable(False)
            if prim.IsA(self.physics.Joint):
                prim.SetActive(False)
                continue
            for schema in schemas:
                if prim.HasAPI(schema):
                    prim.RemoveAPI(schema)
            pending.extend(prim.GetChildren())

    def add_appliance_doors(self, obj, model, bundled_fallback):
        geometry_path = DOOR_ROOTS.get(obj.category, "Geometry")
        doors = APPLIANCE_DOORS[obj.category]
        if bundled_fallback and obj.category in FALLBACK_DOORS:
            name, doors = FALLBACK_DOORS[obj.category]
            geometry_path = f"Orientation/Asset/{name}"
        geometry = self.stage.GetPrimAtPath(model.GetPath().AppendPath(geometry_path))
        if not geometry:
            return
        groups = []
        for name, degrees, accessories in doors:
            door = geometry.GetChild(name)
            if not door:
                return
            transform = self.geom.Xformable(door).GetLocalTransformation()
            pivot = transform.ExtractTranslation()
            rotation = self.gf.Matrix4d(1).SetRotate(
                self.gf.Rotation(self.gf.Vec3d(0, 0, 1), degrees)
            )
            swing = (self.gf.Matrix4d(1).SetTranslate(-pivot) * rotation
                     * self.gf.Matrix4d(1).SetTranslate(pivot))
            groups.append((door, accessories, swing))

        transforms = []
        for door, accessories, swing in groups:
            for prim in (door, *(geometry.GetChild(name) for name in accessories)):
                if prim:
                    xform = self.geom.Xformable(prim)
                    closed = xform.GetLocalTransformation()
                    transforms.append((xform.MakeMatrixXform(), closed, closed * swing))
        self.appliance_doors[obj.object_id] = transforms

    def bind_visual_color(self, fit, model, obj):
        """Apply a reference-matched finish to the selected published geometry."""
        material_path = fit.GetPath().AppendChild("ReferenceFinish")
        material = self.shade.Material.Define(self.stage, material_path)
        shader = self.shade.Shader.Define(self.stage, material_path.AppendChild("Surface"))
        shader.CreateIdAttr("UsdPreviewSurface")
        shader.CreateInput("diffuseColor", self.sdf.ValueTypeNames.Color3f).Set(
            self.gf.Vec3f(*obj.visual_color))
        shader.CreateInput("metallic", self.sdf.ValueTypeNames.Float).Set(obj.visual_metallic)
        shader.CreateInput("roughness", self.sdf.ValueTypeNames.Float).Set(0.48)
        material.CreateSurfaceOutput().ConnectToSource(
            shader.CreateOutput("surface", self.sdf.ValueTypeNames.Token))
        if not obj.visual_material_names:
            self.shade.MaterialBindingAPI.Apply(model).Bind(
                material, self.shade.Tokens.strongerThanDescendants)
            return
        for prim in self.usd.PrimRange(model):
            if not prim.IsA(self.geom.Gprim):
                continue
            bound, _ = self.shade.MaterialBindingAPI(prim).ComputeBoundMaterial()
            if bound and bound.GetPrim().GetName() in obj.visual_material_names:
                self.shade.MaterialBindingAPI.Apply(prim).Bind(
                    material, self.shade.Tokens.strongerThanDescendants)

    def attach_simready_visual(self, path, obj, countertop_slab=False, sink_fixture=None):
        reference = self.visual_reference(
            obj.category, sliced=obj.sliced, countertop_slab=countertop_slab, sink_fixture=sink_fixture,
            cabinet_lower=(obj.placement_z_offset or 0) < -obj.size[2] * 0.4,
            visual_asset=obj.render_asset,
        )
        if reference is None:
            return False
        asset, provenance = reference

        # RTX may retain geometry transforms when a removed reference is
        # immediately recreated at the same prim path. Give each replacement
        # its own visual subtree while retaining the stable logical object ID.
        self.visual_revision += 1
        self.geom.Xform.Define(self.stage, f"{path}/VisualFit")
        fit = self.geom.Xform.Define(self.stage, f"{path}/VisualFit/Revision_{self.visual_revision}")
        model_parent = fit
        residential = self.residential_root is not None and asset.is_relative_to(self.residential_root)
        if residential and obj.category in {"Bed", "Pillow"}:
            # The source bed runs along X and the sofa cushion is upright.
            model_parent = self.geom.Xform.Define(self.stage, fit.GetPath().AppendChild("Orientation"))
            if obj.category == "Bed":
                model_parent.AddRotateZOp().Set(-90)
            else:
                model_parent.AddRotateXOp().Set(90)
        model = self.stage.OverridePrim(model_parent.GetPath().AppendChild("Model"))
        model.GetReferences().AddReference(str(asset))
        variants = model.GetVariantSets()
        for name in ("PhysX", "Newton", "MuJoCo"):
            if variants.HasVariantSet(name):
                variants.GetVariantSet(name).SetVariantSelection("Disabled")
        central = self.central_root is not None and asset.is_relative_to(self.central_root)
        if central or residential or obj.category in BUNDLED_CENTRAL_MODELS:
            self.strip_visual_physics(model)
        if central and obj.category == "Cart":
            # The official rack has open tiers and no tool pegboard.
            panel = self.stage.GetPrimAtPath(model.GetPath().AppendPath("Geometry/panel_01_obj_00"))
            if panel:
                panel.SetActive(False)
        if residential and obj.category == "Bed":
            # Keep the mattress clear for objects placed by the benchmark.
            pillows = self.stage.GetPrimAtPath(model.GetPath().AppendPath("Daybed/PIllows"))
            if pillows:
                pillows.SetActive(False)
        if residential and obj.category == "FloorLamp":
            for prim in self.usd.PrimRange(model):
                if prim.HasAPI(self.lux.LightAPI):
                    # The benchmark supplies its own light for the toggle state.
                    self.lux.LightAPI(prim).GetIntensityAttr().Set(0)
        if not any(prim.IsA(self.geom.Gprim) for prim in
                   self.usd.PrimRange(model, self.usd.TraverseInstanceProxies())):
            self.stage.RemovePrim(fit.GetPath())
            return False
        bounds = self.geom.BBoxCache(
            self.usd.TimeCode.Default(), [self.geom.Tokens.default_, self.geom.Tokens.render]
        ).ComputeRelativeBound(model, fit.GetPrim()).ComputeAlignedRange()
        extent = bounds.GetSize()
        if bounds.IsEmpty() or any(value <= 0 for value in extent):
            self.stage.RemovePrim(fit.GetPath())
            return False

        size = list(obj.size)
        if obj.sliced and obj.category in SLICED_PROPS:
            # Leave a small visible gap between adjacent cut portions while retaining their proxies.
            size[1] *= 0.85
        center = [0, 0, 0]
        if sink_fixture or obj.category in {"DiningTable", "TVStand"} or (
            obj.category == "CounterTop" and not countertop_slab
        ):
            # Extend the furniture to the floor while preserving the placement surface.
            top = obj.position[2] + obj.size[2] / 2
            size[2] = top
            center[2] = obj.size[2] / 2 - top / 2
        if residential and obj.category == "Bed" and obj.placement_z_offset is not None:
            size[2] = obj.size[2] / 2 + obj.placement_z_offset
            center[2] = obj.placement_z_offset - size[2] / 2
        if obj.category == "Bed" and asset.name == "bed_fallback.usdc" and obj.placement_z_offset is not None:
            # The bundled source has a 0.636 m bedding surface below its headboard.
            height = obj.position[2] + obj.placement_z_offset
            size[2] = height * extent[2] / 0.636
            center[2] = size[2] / 2 - obj.position[2]
        scale = self.gf.Vec3d(*(size[i] / extent[i] for i in range(3)))
        midpoint = bounds.GetMidpoint()
        # Face front-facing fixtures and furniture into the room.
        angle = 180 if obj.category in {"Fridge", "Microwave", "Sofa"} else 0
        axes = (-1, -1, 1) if angle else (1, 1, 1)
        offset = self.gf.Vec3d(*(center[i] - midpoint[i] * scale[i] * axes[i] for i in range(3)))
        fit.AddTranslateOp().Set(offset)
        fit.AddRotateZOp().Set(angle)
        fit.AddScaleOp(self.geom.XformOp.PrecisionDouble).Set(scale)
        if obj.category == "DeskLamp" and (asset.parent / "textures/base_color.png").is_file():
            self.bind_texture_material(fit, model, asset.parent / "textures/base_color.png")
        if obj.visual_texture is not None:
            self.bind_texture_material(fit, model, SCENE_DIRECTORY / obj.visual_texture)
        if obj.visual_color is not None:
            self.bind_visual_color(fit, model, obj)
        if obj.category in APPLIANCE_DOORS:
            self.add_appliance_doors(obj, model, asset.parent.name == "fallback")
        self.visual_assets[obj.object_id] = provenance
        return True

    def create_object(self, obj, countertop_slab=False, sink_fixture=None):
        path = f"/World/Objects/{obj.object_id}"
        pose = self.geom.Xform.Define(self.stage, path)
        prim = pose.GetPrim()
        prim.CreateAttribute("benchmark:id", self.sdf.ValueTypeNames.String).Set(obj.object_id)
        prim.CreateAttribute("benchmark:category", self.sdf.ValueTypeNames.String).Set(obj.category)
        cube = self.geom.Cube.Define(self.stage, f"{path}/Proxy")
        cube.CreateSizeAttr(1)
        self.physics.CollisionAPI.Apply(cube.GetPrim())
        if obj.pickupable:
            body = self.physics.RigidBodyAPI.Apply(prim)
            body.CreateKinematicEnabledAttr(True)
            self.physics.MassAPI.Apply(prim).CreateMassAttr(0.2)
        translate = pose.AddTranslateOp()
        rotate = pose.AddRotateZOp()
        pitch = pose.AddRotateYOp()
        scale = cube.AddScaleOp()
        if obj.component_of:
            # The parent asset already contains this physical component.
            cube.MakeInvisible()
            self.visual_assets[obj.object_id] = (
                f"{self.visual_assets[obj.component_of]}#component:{obj.category}"
            )
        elif self.attach_simready_visual(path, obj, countertop_slab, sink_fixture):
            cube.MakeInvisible()
        self.objects[obj.object_id] = pose, cube, translate, rotate, pitch, scale
        self.object_shapes[obj.object_id] = (
            obj.score_category, obj.size, countertop_slab, sink_fixture, obj.placement_z_offset, obj.render_asset, obj.component_of,
            obj.visual_color, obj.visual_texture, obj.visual_metallic, obj.visual_material_names,
        )
        if obj.category in {"FloorLamp", "DeskLamp"} and obj.toggleable:
            emitter = self.lux.SphereLight.Define(self.stage, f"{path}/Emitter")
            emitter.CreateColorAttr((1.0, 0.86, 0.68))
            emitter.CreateRadiusAttr(0.035)
            emitter.CreateIntensityAttr(0)
            # Place the light below the shade to illuminate the visible room.
            self.geom.Xformable(emitter.GetPrim()).AddTranslateOp().Set(
                self.gf.Vec3d(0, 0, obj.size[2] * 0.26)
            )
            self.lights[obj.object_id] = (emitter,)
        elif obj.category in {"Fridge", "Microwave"}:
            # Existing appliance materials can be highly reflective. Illuminate
            # their exterior and the actual cavity without changing the meshes.
            fill = self.lux.SphereLight.Define(self.stage, f"{path}/FrontFill")
            fill.CreateColorAttr((1.0, 0.98, 0.94))
            fill.CreateRadiusAttr(0.14)
            fill.CreateIntensityAttr(1700 if obj.category == "Fridge" else 500)
            self.geom.Xformable(fill.GetPrim()).AddTranslateOp().Set(
                self.gf.Vec3d(-obj.size[0] * 1.4, 0, obj.size[2] * 0.30)
            )
            emitters = []
            locations = ([(-0.20, side * 0.23, level)
                          for side in (-1, 1) for level in (-0.16, 0.25)]
                         if obj.category == "Fridge" else [(-0.12, 0, 0.24)])
            for index, location in enumerate(locations):
                emitter = self.lux.SphereLight.Define(self.stage, f"{path}/InteriorLight{index}")
                emitter.CreateColorAttr((1.0, 0.98, 0.94))
                emitter.CreateRadiusAttr(0.025)
                emitter.CreateIntensityAttr(0)
                self.geom.Xformable(emitter.GetPrim()).AddTranslateOp().Set(
                    self.gf.Vec3d(*(fraction * size for fraction, size in zip(location, obj.size)))
                )
                emitters.append(emitter)
            self.lights[obj.object_id] = tuple(emitters)

    def countertop_has_support(self, obj, objects):
        if obj.category != "CounterTop" or obj.size[2] >= 0.2:
            return False
        x, y, z = obj.position
        bottom = z - obj.size[2] / 2
        return any(
            support.category in {"Cabinet", "Dresser", "DrawerUnit"}
            and abs(support.position[0] - x) <= support.size[0] / 2
            and abs(support.position[1] - y) <= support.size[1] / 2
            and abs(support.position[2] + support.size[2] / 2 - bottom) <= 0.08
            for support in objects.values()
        )

    def wall_with_openings(self, name, side, fixed, low, high, openings, material):
        """Build tiled wall quads around window rectangles, with continuous UVs."""
        holes = [(max(low, o["along"]-o["width"]/2), min(high, o["along"]+o["width"]/2),
                  max(0, o["center_z"]-o["height"]/2), min(2.5, o["center_z"]+o["height"]/2))
                 for o in openings if o["side"] == side]
        horizontal = sorted({low, high, *(v for h in holes for v in h[:2])})
        vertical = sorted({0, 2.5, *(v for h in holes for v in h[2:])})
        points, uv = [], []
        for a,b in zip(horizontal,horizontal[1:]):
            for c,d in zip(vertical,vertical[1:]):
                if any(x0 <= (a+b)/2 <= x1 and z0 <= (c+d)/2 <= z1
                       for x0,x1,z0,z1 in holes):
                    continue
                corners=[(a,c),(b,c),(b,d),(a,d)]
                if side in {"back","left"}:
                    corners.reverse()
                for along,z in corners:
                    point=(fixed,along,z) if side in {"back","front"} else (along,fixed,z)
                    points.append(self.gf.Vec3f(*point))
                    uv.append(self.gf.Vec2f((along-low)/2,z/2))
        mesh=self.geom.Mesh.Define(self.stage,f"/World/{name}")
        mesh.CreateFaceVertexCountsAttr([4]*(len(points)//4))
        mesh.CreateFaceVertexIndicesAttr(list(range(len(points))))
        mesh.CreatePointsAttr(points)
        mesh.CreateSubdivisionSchemeAttr("none")
        mesh.CreateDoubleSidedAttr(True)
        self.geom.PrimvarsAPI(mesh).CreatePrimvar(
            "st", self.sdf.ValueTypeNames.TexCoord2fArray, self.geom.Tokens.vertex).Set(uv)
        mesh.GetPrim().CreateRelationship("material:binding").SetTargets([material])

    def adjust_room_shell(self, bounds, openings=()):
        # Preserve the rear fixture wall and texture scale while adapting
        # the floor and side wall to the reference's navigable footprint.
        xmin, xmax, ymin, ymax = bounds or (-2.5, 1.278, -2.5, 2.348)
        width, depth = xmax-xmin, ymax-ymin
        cx, cy = (xmin+xmax)/2, (ymin+ymax)/2
        for name, translation, scale in (
            ("Floor", (cx,cy,-.06), (width+.10,depth+.10,.12)),
            ("BackWall", (xmax+.052,cy,1.25), (.1,depth,2.5)),
            ("SideWall", (cx,ymax+.052,1.25), (width,.1,2.5)),
        ):
            prim = self.stage.GetPrimAtPath(f"/World/{name}")
            prim.GetAttribute("xformOp:translate").Set(self.gf.Vec3d(*translation))
            prim.GetAttribute("xformOp:scale").Set(self.gf.Vec3d(*scale))
        wall_material = self.sdf.Path("/World/RoomMaterials/" +
            ("BathroomWall" if self.scene_asset=="bathroom.usda" else "KitchenWall"))
        for name, points, u, v, material in (
            ("NearSideWallSurface", [(xmax,ymin,0),(xmin,ymin,0),(xmin,ymin,2.5),(xmax,ymin,2.5)],
             width/2,1.25,wall_material),
            ("FrontWallSurface", [(xmin,ymin,0),(xmin,ymax,0),(xmin,ymax,2.5),(xmin,ymin,2.5)],
             depth/2,1.25,wall_material),
            ("CeilingSurface", [(xmin,ymax,2.5),(xmax,ymax,2.5),(xmax,ymin,2.5),(xmin,ymin,2.5)],
             width/2,depth/2,self.sdf.Path("/World/RoomMaterials/KitchenWall")),
        ):
            mesh = self.geom.Mesh.Define(self.stage, f"/World/{name}")
            mesh.CreateFaceVertexCountsAttr([4])
            mesh.CreateFaceVertexIndicesAttr([0,1,2,3])
            mesh.CreateSubdivisionSchemeAttr("none")
            mesh.CreatePointsAttr([self.gf.Vec3f(*point) for point in points])
            uv = self.geom.PrimvarsAPI(mesh).CreatePrimvar(
                "st", self.sdf.ValueTypeNames.TexCoord2fArray, self.geom.Tokens.vertex)
            uv.Set([self.gf.Vec2f(*point) for point in ((0,0),(u,0),(u,v),(0,v))])
            mesh.GetPrim().CreateRelationship("material:binding").SetTargets([material])
        # The original solid cube walls would obscure the apertures in the mesh.
        for name in ("BackWall", "SideWall"):
            self.geom.Imageable(self.stage.GetPrimAtPath(f"/World/{name}")).MakeInvisible()
        light = self.lux.RectLight.Define(self.stage, "/World/RoomCeilingLight")
        light.CreateIntensityAttr(16000)
        light.CreateWidthAttr(1.1)
        light.CreateHeightAttr(1.1)
        light.CreateColorAttr((1.0,.95,.88))
        light_xform = self.geom.Xformable(light)
        light_xform.ClearXformOpOrder()
        light_xform.AddTranslateOp().Set(self.gf.Vec3d(cx,cy,2.43))
        for name, points, u, v in (
            ("FloorSurface", [(xmin,ymin,.002),(xmax,ymin,.002),(xmax,ymax,.002),(xmin,ymax,.002)],width/1.7,depth/1.7),
            ("BackWallSurface", [(xmax,ymax,0),(xmax,ymin,0),(xmax,ymin,2.5),(xmax,ymax,2.5)],depth/2,1.25),
            ("SideWallSurface", [(xmin,ymax,0),(xmax,ymax,0),(xmax,ymax,2.5),(xmin,ymax,2.5)],width/2,1.25),
        ):
            prim = self.stage.GetPrimAtPath(f"/World/{name}")
            self.geom.Mesh(prim).GetPointsAttr().Set([self.gf.Vec3f(*point) for point in points])
            prim.GetAttribute("primvars:st").Set([self.gf.Vec2f(*uv) for uv in
                    ((0,0),(u,0),(u,v),(0,v))])
        for name, side, fixed, low, high in (
            ("BackWallSurface","back",xmax,ymin,ymax),
            ("FrontWallSurface","front",xmin,ymin,ymax),
            ("SideWallSurface","right",ymax,xmin,xmax),
            ("NearSideWallSurface","left",ymin,xmin,xmax),
        ):
            self.wall_with_openings(name, side, fixed, low, high, openings, wall_material)
        # Each measured internal wall segment has its own opening and extent.
        self.stage.RemovePrim("/World/EntrancePartitions")
        for index, opening in enumerate(openings):
            partition = opening.get("partition")
            if not partition:
                continue
            side = "back" if partition["axis"] == 0 else "right"
            self.wall_with_openings(f"EntrancePartitions/Wall_{index}", side,
                                    partition["fixed"], partition["low"], partition["high"],
                                    [{**opening, "side": side}], wall_material)

    def sync(self, state):
        scene_changed = state.scene_asset != self.scene_asset
        if scene_changed:
            path = SCENE_DIRECTORY / state.scene_asset
            if not path.is_file():
                raise ValueError(f"Missing authored USD scene: {path}")
            self.stage.GetRootLayer().subLayerPaths = [str(path)]
            self.scene_asset = state.scene_asset

        shell_changed = (scene_changed or state.room_bounds != self.room_bounds
                         or state.openings != self.room_openings)
        if shell_changed:
            self.adjust_room_shell(state.room_bounds, state.openings)
            self.room_bounds = state.room_bounds
            self.room_openings = state.openings

        if state.supplemental_lights != self.supplemental_lights:
            self.stage.RemovePrim("/World/SupplementalLights")
            for index, (x, y, z, intensity) in enumerate(state.supplemental_lights):
                light = self.lux.SphereLight.Define(
                    self.stage, f"/World/SupplementalLights/Light{index}")
                light.CreateRadiusAttr(.18)
                light.CreateIntensityAttr(intensity)
                self.geom.Xformable(light).AddTranslateOp().Set(self.gf.Vec3d(x, y, z))
            self.supplemental_lights = state.supplemental_lights
            self.rgb_needs_settling = True

        removed = self.objects.keys() - state.objects.keys()
        room = state.scene_asset.removesuffix(".usda")
        shapes = {obj.object_id: (obj.score_category, obj.size, self.countertop_has_support(obj, state.objects),
                                  sink_fixture(obj, room, state.objects), obj.placement_z_offset, obj.render_asset, obj.component_of,
                                  obj.visual_color, obj.visual_texture, obj.visual_metallic, obj.visual_material_names)
                  for obj in state.objects.values()}
        resized = {obj_id for obj_id in self.objects.keys() & state.objects.keys()
                   if self.object_shapes[obj_id] != shapes[obj_id]}
        added = state.objects.keys() - self.objects.keys()
        self.rgb_needs_settling |= bool(shell_changed or added or removed or resized)
        for obj_id in removed | resized:
            self.stage.RemovePrim(f"/World/Objects/{obj_id}")
            del self.objects[obj_id]
            del self.object_shapes[obj_id]
            self.visual_assets.pop(obj_id, None)
            self.lights.pop(obj_id, None)
            self.appliance_doors.pop(obj_id, None)

        if state.camera_fov != self.camera_fov:
            camera = self.geom.Camera(self.stage.GetPrimAtPath("/World/HeadCamera"))
            camera.GetFocalLengthAttr().Set(12.0 / tan(radians(state.camera_fov)/2))
            self.camera_fov = state.camera_fov
        eye = self.gf.Vec3d(*state.eye)
        look = self.gf.Vec3d(*state.look)
        self.camera_pose.Set(self.gf.Matrix4d(1).SetLookAt(
            eye, look, self.gf.Vec3d(0, 0, 1)).GetInverse())

        held = state.objects.get(state.holding)
        offset = None
        if held:
            dx, dy = look[0] - eye[0], look[1] - eye[1]
            distance = hypot(dx, dy)
            held_position = (eye[0] + 0.32 * dx / distance - 0.13 * dy / distance,
                             eye[1] + 0.32 * dy / distance + 0.13 * dx / distance,
                             eye[2] - 0.30)
            offset = tuple(new - old for new, old in zip(held_position, held.position))

        # Components can refer to a later-authored furniture record. Create the
        # owning visual first so the component can reference its existing asset.
        for obj in sorted(state.objects.values(), key=lambda obj: bool(obj.component_of)):
            if obj.object_id not in self.objects:
                self.create_object(obj, *shapes[obj.object_id][2:4])
            if obj.component_of:
                self.visual_assets[obj.object_id] = (
                    f"{self.visual_assets[obj.component_of]}#component:{obj.category}"
                )
            pose, cube, translate, rotate, pitch, scale = self.objects[obj.object_id]
            position = obj.position
            ancestors = tuple(state.ancestors(obj))
            if offset is not None and (obj is held or any(parent is held for parent in ancestors)):
                position = tuple(value + delta for value, delta in zip(position, offset))
            translate.Set(self.gf.Vec3d(*position))
            # An opened appliance body shifts to reveal its interaction space.
            doors = self.appliance_doors.get(obj.object_id, ())
            for operation, closed, opened in doors:
                operation.Set(opened if obj.opened else closed)
            rotate_as_door = (obj.category in {"Cabinet", "Drawer", "Fridge", "Microwave", "Safe", "Box"}
                              and obj.opened and not obj.slide_on_open and not doors
                              and not obj.opened_visual_asset)
            if rotate_as_door:
                translate.Set(self.gf.Vec3d(position[0] + obj.size[0] / 2,
                                             position[1] + obj.size[1] / 2, position[2]))
            if obj.category == "ShowerDoor" and obj.opened:
                angle=radians(obj.yaw)
                swing=radians(75)
                radius=obj.size[1]/2
                # Rotate the door about the outer edge rather than its center.
                hx,hy=-radius*sin(angle),radius*cos(angle)
                dx= hx*(1-cos(swing))+hy*sin(swing)
                dy= hy*(1-cos(swing))-hx*sin(swing)
                translate.Set(self.gf.Vec3d(position[0]+dx,position[1]+dy,position[2]))
                rotate.Set(obj.yaw+75)
            else:
                rotate.Set(obj.yaw + (68 if rotate_as_door else 0))
            pitch.Set(obj.pitch)
            scale.Set(self.gf.Vec3f(*obj.size))
            color = tuple(min(1.0, channel + 0.28) for channel in obj.color) if obj.toggled else obj.color
            cube.CreateDisplayColorAttr().Set([self.gf.Vec3f(*color)])
            hidden = any(parent.openable and not parent.opened for parent in ancestors)
            pose.GetVisibilityAttr().Set(self.geom.Tokens.invisible if hidden else self.geom.Tokens.inherited)
            for emitter in self.lights.get(obj.object_id, ()):
                enabled = obj.opened if obj.category in {"Fridge", "Microwave"} else obj.toggled
                intensity = {"Fridge": 4500.0, "Microwave": 3200.0}.get(obj.category, 1900.0)
                emitter.GetIntensityAttr().Set(intensity if enabled and not hidden else 0.0)
            prim = pose.GetPrim()
            prim.CreateAttribute("benchmark:state", self.sdf.ValueTypeNames.String).Set(
                ",".join(sorted(obj.processes | ({"sliced"} if obj.sliced else set())))
            )

        if self.rgb_needs_settling:
            self.context.reset_renderer_accumulation()
        frame = self.capture_rgb(self.rgb_needs_settling)
        self.rgb_needs_settling = False
        return frame

    def capture_rgb(self, settle):
        # RGB shape can be valid while RTX is still streaming newly referenced assets.
        required_frames = 3 if settle else 1
        # Cold material compilation for external USD packs can exceed 30 seconds.
        deadline = monotonic() + (120 if settle else 30)
        settled_frames = 0
        attempts = 0
        while True:
            self.capture.step(rt_subframes=4)
            attempts += 1
            frame = self.camera.get_rgb()
            valid = frame is not None and frame.shape == (self.resolution, self.resolution, 3)
            if settle and self.context.get_stage_streaming_status():
                settled_frames = 0
            else:
                settled_frames = settled_frames + 1 if valid else 0
            if settled_frames >= required_frames:
                return frame.copy()
            if (not settle and attempts >= 4) or monotonic() >= deadline:
                shape = None if frame is None else frame.shape
                raise RuntimeError(
                    f"Isaac Sim RGB did not become ready for {self.scene_asset} "
                    f"({settled_frames}/{required_frames} settled frames, last shape {shape})"
                )

    def close(self):
        self.app.close()
