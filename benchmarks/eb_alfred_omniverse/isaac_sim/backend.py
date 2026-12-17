"""Isaac Sim 5.1 USD and RGB adapter for authored indoor scenes."""

from math import hypot
from pathlib import Path
from time import monotonic

from .central_assets import MODELS, model_path, model_source
from .scene import SCENE_DIRECTORY


SIMREADY_PROPS = Path("Assets/simready_content/common_assets/props")
SIMREADY_MODELS = {
    "ArmChair": "armchair",
    "Bowl": "blackandbrassbowl_large",
    "Cabinet": "whitehome01",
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
}

ROOM_PROPS = {
    "BathtubBasin": "bathtub",
    "Bed": "bed",
    "CD": "compact_disc",
    "CellPhone": "cell_phone",
    "Drawer": "drawer",
    "Watch": "wristwatch",
    "FloorLamp": "floor_lamp",
    "KeyChain": "key_chain",
    "Lettuce": "lettuce",
    "Newspaper": "newspaper",
    "Pillow": "pillow",
    "RemoteControl": "remote_control",
    "WateringCan": "watering_can",
}


# The pinned appliance meshes are positioned around hinges in model space.
APPLIANCE_DOORS = {
    "Microwave": (
        ("door_01_obj_00", -78, ("door_glass_01_obj_00", "screen_01_obj_00")),
    ),
    "Fridge": (
        ("door_01_obj_00", 72, ("shutter_01_obj_00",)),
        ("door_02_obj_00", -72, ("screen_01_obj_00", "button_01_obj_00")),
    ),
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
            self.rgb_needs_settling = False
            self.capture = rep.orchestrator
            core, prerelease, *_, build = get_version()
            self.version = core + (f"-{prerelease}" if prerelease else "") + (f"+{build}" if build else "")
            self.objects = {}
            self.lights = {}
            self.appliance_doors = {}
            self.object_shapes = {}
        except BaseException:
            self.app.close()
            raise

    def visual_reference(self, category):
        central_name = MODELS.get(category)
        if central_name and self.central_root is not None:
            relative = model_path(central_name)
            asset = self.central_root / relative
            if asset.is_file():
                dataset, revision = model_source(central_name)
                return asset, f"{dataset}@{revision}/{relative.as_posix()}"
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
        if name := ROOM_PROPS.get(category):
            relative = Path("props", f"{name}.usda")
            return SCENE_DIRECTORY / relative, relative.as_posix()
        return None

    def bind_desk_lamp_material(self, fit, model, texture):
        # Use the published albedo with a USD Preview Surface in Isaac Sim 5.1.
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

        path = fit.GetPath().AppendChild("DeskLampMaterial")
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

    def add_appliance_doors(self, obj, model):
        geometry = model.GetChild("Geometry")
        if not geometry:
            return
        groups = []
        for name, degrees, accessories in APPLIANCE_DOORS[obj.category]:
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

    def attach_simready_visual(self, path, obj):
        reference = self.visual_reference(obj.category)
        if reference is None:
            return False
        asset, provenance = reference

        fit = self.geom.Xform.Define(self.stage, f"{path}/VisualFit")
        model_parent = fit
        residential = self.residential_root is not None and asset.is_relative_to(self.residential_root)
        if residential and obj.category in {"Bed", "Pillow"}:
            # The source bed runs along X and the sofa cushion is upright.
            model_parent = self.geom.Xform.Define(self.stage, f"{path}/VisualFit/Orientation")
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
        if central or residential:
            self.strip_visual_physics(model)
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
        center = [0, 0, 0]
        if obj.category == "DiningTable":
            # The proxy describes the tabletop, so extend the legs to the floor.
            top = obj.position[2] + obj.size[2] / 2
            size[2] = top
            center[2] = obj.size[2] / 2 - top / 2
        if residential and obj.category == "Bed" and obj.placement_z_offset is not None:
            size[2] = obj.size[2] / 2 + obj.placement_z_offset
            center[2] = obj.placement_z_offset - size[2] / 2
        scale = self.gf.Vec3d(*(size[i] / extent[i] for i in range(3)))
        midpoint = bounds.GetMidpoint()
        # Face front-facing fixtures and furniture into the room.
        angle = 180 if obj.category in {"Fridge", "Microwave", "Toilet", "Sofa"} else 0
        axes = (-1, -1, 1) if angle else (1, 1, 1)
        offset = self.gf.Vec3d(*(center[i] - midpoint[i] * scale[i] * axes[i] for i in range(3)))
        fit.AddTranslateOp().Set(offset)
        fit.AddRotateZOp().Set(angle)
        fit.AddScaleOp(self.geom.XformOp.PrecisionDouble).Set(scale)
        if obj.category == "DeskLamp":
            self.bind_desk_lamp_material(fit, model, asset.parent / "textures/base_color.png")
        if obj.category in APPLIANCE_DOORS:
            self.add_appliance_doors(obj, model)
        self.visual_assets[obj.object_id] = provenance
        return True

    def create_object(self, obj):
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
        scale = cube.AddScaleOp()
        if self.attach_simready_visual(path, obj):
            cube.MakeInvisible()
        self.objects[obj.object_id] = pose, cube, translate, rotate, scale
        self.object_shapes[obj.object_id] = obj.size
        if obj.category in {"FloorLamp", "DeskLamp"} and obj.toggleable:
            emitter = self.lux.SphereLight.Define(self.stage, f"{path}/Emitter")
            emitter.CreateColorAttr((1.0, 0.86, 0.68))
            emitter.CreateRadiusAttr(0.035)
            emitter.CreateIntensityAttr(0)
            # Place the light below the shade to illuminate the visible room.
            self.geom.Xformable(emitter.GetPrim()).AddTranslateOp().Set(
                self.gf.Vec3d(0, 0, obj.size[2] * 0.26)
            )
            self.lights[obj.object_id] = emitter

    def sync(self, state):
        scene_changed = state.scene_asset != self.scene_asset
        if scene_changed:
            path = SCENE_DIRECTORY / state.scene_asset
            if not path.is_file():
                raise ValueError(f"Missing authored USD scene: {path}")
            self.stage.GetRootLayer().subLayerPaths = [str(path)]
            self.scene_asset = state.scene_asset

        removed = self.objects.keys() - state.objects.keys()
        resized = {obj_id for obj_id in self.objects.keys() & state.objects.keys()
                   if self.object_shapes[obj_id] != state.objects[obj_id].size}
        added = state.objects.keys() - self.objects.keys()
        self.rgb_needs_settling |= bool(scene_changed or added or removed or resized)
        for obj_id in removed | resized:
            self.stage.RemovePrim(f"/World/Objects/{obj_id}")
            del self.objects[obj_id]
            del self.object_shapes[obj_id]
            self.visual_assets.pop(obj_id, None)
            self.lights.pop(obj_id, None)
            self.appliance_doors.pop(obj_id, None)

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

        for obj in state.objects.values():
            if obj.object_id not in self.objects:
                self.create_object(obj)
            pose, cube, translate, rotate, scale = self.objects[obj.object_id]
            position = obj.position
            ancestors = tuple(state.ancestors(obj))
            if offset is not None and (obj is held or any(parent is held for parent in ancestors)):
                position = tuple(value + delta for value, delta in zip(position, offset))
            translate.Set(self.gf.Vec3d(*position))
            # An opened appliance body shifts to reveal its interaction space.
            doors = self.appliance_doors.get(obj.object_id, ())
            for operation, closed, opened in doors:
                operation.Set(opened if obj.opened else closed)
            rotate_as_door = obj.opened and not obj.slide_on_open and not doors
            if rotate_as_door:
                translate.Set(self.gf.Vec3d(position[0] + obj.size[0] / 2,
                                             position[1] + obj.size[1] / 2, position[2]))
            rotate.Set(68 if rotate_as_door else 0)
            scale.Set(self.gf.Vec3f(*obj.size))
            color = tuple(min(1.0, channel + 0.28) for channel in obj.color) if obj.toggled else obj.color
            cube.CreateDisplayColorAttr().Set([self.gf.Vec3f(*color)])
            hidden = any(parent.openable and not parent.opened for parent in ancestors)
            pose.GetVisibilityAttr().Set(self.geom.Tokens.invisible if hidden else self.geom.Tokens.inherited)
            if emitter := self.lights.get(obj.object_id):
                emitter.GetIntensityAttr().Set(1900.0 if obj.toggled and not hidden else 0.0)
            prim = pose.GetPrim()
            prim.CreateAttribute("benchmark:state", self.sdf.ValueTypeNames.String).Set(
                ",".join(sorted(obj.processes | ({"sliced"} if obj.sliced else set())))
            )

        if scene_changed:
            self.context.reset_renderer_accumulation()
        frame = self.capture_rgb(self.rgb_needs_settling)
        self.rgb_needs_settling = False
        return frame

    def capture_rgb(self, settle):
        # RGB shape can be valid while RTX is still streaming newly referenced assets.
        required_frames = 3 if settle else 1
        deadline = monotonic() + 30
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
