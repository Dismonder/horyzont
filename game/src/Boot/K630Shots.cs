using Godot;

using Horyzont.Client;
using Horyzont.Client.Blocks;
using Horyzont.Client.Tools;
using Horyzont.Core.BlockEntities;
using Horyzont.Core.Ids;
using Horyzont.Core.Items;
using Horyzont.Core.Operations;
using Horyzont.Core.World.Constructs;
using Horyzont.Core.World.Terrain;
using Horyzont.Game.Client.Character;
using Horyzont.Game.Client.Tools;
using Horyzont.Game.Content;
using Horyzont.Game.Frames;
using Horyzont.Server;

using NumQuaternion = System.Numerics.Quaternion;
using NumVector3 = System.Numerics.Vector3;

namespace Horyzont.Game.Boot;

/// <summary>
/// Temporary screenshot driver of package K6-30 (CI only, never merged). The environment variable K630_SHOT picks the scene and
/// K630_OUT the output folder. The world is changed with the server operations of the game; the pictures are the real viewport.
/// </summary>
public sealed partial class K630Shots(GameComposition game, string shot, string outDir) : Node, IToolInputSource, ILocalInputSource
{
    private const string Stone = "core:stone_block";
    private const string Door = "core:wood_door";
    private const string Lamp = "core:lamp";
    private const string WoodChest = "core:chest_wood";
    private const string MetalChest = "core:chest_metal";
    private const string Bed = "core:bed";

    private Camera3D? _camera;
    private float _yaw;
    private float _pitch;
    private bool _interact;

    private ServerRuntime Server => game.Server!;

    private LocalPlayer Player => game.LocalPlayer!;

    private PlayerId Me => Server.State.Players.All[0].Player;

    LocalInputSample ILocalInputSource.Take()
    {
        var sample = new LocalInputSample(0f, 0f, default, _yaw, _pitch);
        _yaw = 0f;
        _pitch = 0f;
        return sample;
    }

    ToolInputFrame IToolInputSource.Take()
    {
        var frame = default(ToolInputFrame) with { BlockInteract = _interact };
        _interact = false;
        return frame;
    }

    public override void _Ready() => _ = RunAsync();

    private async Task RunAsync()
    {
        try
        {
            await StartSceneAsync();
            GD.Print("K630 DONE");
        }
        catch (Exception exception)
        {
            GD.PrintErr($"K630 FAILED: {exception}");
        }

        GetTree().Root.PropagateNotification((int)NotificationWMCloseRequest);
    }

    private async Task StartSceneAsync()
    {
        var ready = await WaitAsync(
            "world",
            () => game.Server is { RuntimeState: ServerRuntimeState.Running } server
                && game.LocalPlayer is { IsActive: true }
                && game.Tools?.Interaction is not null
                && server.State.Players.All.Count == 1
                && server.State.Containers.TryGetOfPlayer(Me, ContainerKind.PlayerBag, out _),
            600);
        if (!ready)
        {
            throw new TimeoutException("K630: the world did not start");
        }

        Player.InputSource = this;
        game.Tools!.InputSource = this;
        foreach (var help in Descendants(GetTree().Root).OfType<HelpOverlay>())
        {
            help.Visible = false; // the developer help text; a player hides it with F1
        }

        await SettleAsync(600, 120);

        switch (shot)
        {
            case "door":
                await DoorAsync();
                break;
            case "lamp":
                await LampAsync();
                break;
            case "blocks":
                await BlocksAsync();
                break;
            case "prompts":
                await PromptsAsync();
                break;
            case "chest-wood":
                await ChestScreenAsync(WoodChest, 20);
                break;
            case "chest-metal":
                await ChestScreenAsync(MetalChest, 40);
                break;
            default:
                throw new InvalidOperationException($"K630: unknown shot {shot}");
        }
    }

    private async Task DoorAsync()
    {
        var (ground, forward, _) = await FreeCameraSiteAsync(2f);
        var door = Place(ground, forward, Door);
        SetBlock(door, 0, 1, 0, Door);
        Frame(door);

        // Light the face the camera looks at: the sun is up and as far towards that face as the day cycle allows.
        var up = TerrainMath.UpAt(ground);
        var normal = NumVector3.Transform(NumVector3.UnitZ, door.Rotation);
        SetSun(sun => NumVector3.Dot(sun, up) > 0.35f
            ? NumVector3.Dot(sun, normal) + (0.3f * NumVector3.Dot(sun, up))
            : NumVector3.Dot(sun, up) - 2f);
        GD.Print($"K630 door face normal {normal}, up {up}");

        Look(door.Local(1.9f, 1.7f, 4.8f), door.Local(0.5f, 1.3f, 0.5f), 55f);
        await SaveAsync("door-closed");

        var type = BlockType(Door);
        Apply(new CompoundOp([
            new BlockFunctionStateSetOp(door.Construct, new CellPos(0, 0, 0), type, 1),
            new BlockFunctionStateSetOp(door.Construct, new CellPos(0, 1, 0), type, 1)]));
        await SaveAsync("door-open");
    }

    private async Task LampAsync()
    {
        var (ground, forward, _) = await FreeCameraSiteAsync(3f);
        var lamp = Place(ground, forward, Lamp);
        var wall = Place(Ground(lamp.Local(0.5f, 0f, -1.5f)), forward, Stone);
        for (var x = -2; x <= 2; x++)
        {
            for (var y = 0; y <= 1; y++)
            {
                if (x != 0 || y != 0)
                {
                    SetBlock(wall, x, y, 0, Stone);
                }
            }
        }

        Look(lamp.Local(2.0f, 1.9f, 4.0f), lamp.Local(0.5f, 0.6f, 0f), 55f);
        var up = TerrainMath.UpAt(ground);
        var type = BlockType(Lamp);

        // By day, with the sun towards the face the camera looks at; only the lamp differs between the two pictures.
        var normal = NumVector3.Transform(NumVector3.UnitZ, lamp.Rotation);
        void Noon() => SetSun(sun => NumVector3.Dot(sun, up) > 0.35f
            ? NumVector3.Dot(sun, normal) + (0.3f * NumVector3.Dot(sun, up))
            : NumVector3.Dot(sun, up) - 2f);
        Noon();
        await SaveAsync("lamp-off-day");
        Apply(new BlockFunctionStateSetOp(lamp.Construct, new CellPos(0, 0, 0), type, 1));
        Noon();
        await SaveAsync("lamp-on-day");
        Apply(new BlockFunctionStateSetOp(lamp.Construct, new CellPos(0, 0, 0), type, 0));

        // Dusk: the sun just below the horizon. Night: far below it.
        // The same sun is set before both dusk pictures, so only the lamp differs between them.
        void Dusk() => SetSun(sun => -MathF.Abs(NumVector3.Dot(sun, up) + 0.02f));
        Dusk();
        await SaveAsync("lamp-off-dusk");
        Apply(new BlockFunctionStateSetOp(lamp.Construct, new CellPos(0, 0, 0), type, 1));
        Dusk();
        await SaveAsync("lamp-on-dusk");
        SetSun(sun => -MathF.Abs(NumVector3.Dot(sun, up) + 0.6f));
        await SaveAsync("lamp-on-night");
        Apply(new BlockFunctionStateSetOp(lamp.Construct, new CellPos(0, 0, 0), type, 0));
        await SaveAsync("lamp-off-night");
    }

    private async Task BlocksAsync()
    {
        var (ground, forward, right) = await FreeCameraSiteAsync(3f);
        SetSun(Day(ground, forward));

        AddChest(Place(Ground(ground - (right * 1.8f)), forward, WoodChest), WoodChest, 20);
        AddChest(Place(Ground(ground), forward, MetalChest), MetalChest, 40);
        var bed = Place(Ground(ground + (right * 1.8f)), forward, Bed);
        Apply(new BlockEntitySetOp(bed.Construct, new CellPos(0, 0, 0), BlockType(Bed), new BedBlockState(PlayerId.None)));

        var up = TerrainMath.UpAt(ground);
        Look(ground - (forward * 4.2f) + (right * 0.9f) + (up * 2.3f), ground + (up * 0.35f), 55f);
        await SaveAsync("blocks-day");
        Look(ground - (forward * 2.8f) + (right * 3.8f) + (up * 2.0f), ground + (up * 0.35f), 55f);
        await SaveAsync("blocks-day-side");
    }

    private async Task PromptsAsync()
    {
        var chest = await AimedPlaceAsync(WoodChest, -0.48f, 2.0f);
        AddChest(chest, WoodChest, 20);
        await ExpectPromptAsync(BlockPromptKind.OpenChest);
        await SaveAsync("prompt-chest");

        // The crosshair beside the chest: the manipulator still digs next to a block.
        _yaw = 0.45f;
        await SettleAsync(60, 20);
        await SaveAsync("dig-beside-chest");
        _yaw = -0.45f;
        await SettleAsync(60, 20);

        _yaw = 1.6f;
        _pitch = 0.29f;
        await SettleAsync(60, 20);
        var door = await AimedPlaceAsync(Door, 0f, 2.3f);
        SetBlock(door, 0, 1, 0, Door);
        Frame(door);
        await ExpectPromptAsync(BlockPromptKind.OpenDoor);
        await SaveAsync("prompt-door");

        _interact = true;
        await SettleAsync(120, 30);
        GD.Print($"K630 prompt after E: {game.Tools!.Interaction!.Prompt?.Kind.ToString() ?? "none"}");
        await SaveAsync("prompt-door-after-e");
    }

    private async Task ChestScreenAsync(string key, ushort size)
    {
        var chest = await AimedPlaceAsync(key, -0.48f, 2.0f);
        var container = AddChest(chest, key, size);
        var content = SurvivalContentLoader.Load();

        var slot = 0;
        foreach (var (item, count) in new[] { ("core:stone", 40), ("core:soil", 25), ("core:sand", 12), ("core:ore", 7), ("core:multitool", 1) })
        {
            AddItem(content, container, slot++, item, count);
        }

        if (!Server.State.Containers.TryGetOfPlayer(Me, ContainerKind.PlayerBag, out var bag))
        {
            throw new InvalidOperationException("K630: no player bag");
        }

        var free = Enumerable.Range(0, bag.Size).Where(i => bag.GetSlot(i).IsEmpty).Take(4).ToArray();
        var loot = new[] { ("core:stone", 15), ("core:ore", 30), ("core:sand", 50), ("core:soil", 3) };
        for (var i = 0; i < loot.Length && i < free.Length; i++)
        {
            AddItem(content, bag.Id, free[i], loot[i].Item1, loot[i].Item2);
        }

        await ExpectPromptAsync(BlockPromptKind.OpenChest);
        _interact = true;
        if (!await WaitAsync("chest screen", () => game.Inventory is { IsOpen: true } inventory && inventory.Chests.IsOpen, 120))
        {
            throw new TimeoutException("K630: the chest screen did not open");
        }

        GD.Print($"K630 access switch: {game.Inventory!.Chests.CanConfigureAccess}");
        await SaveAsync($"{shot}-{TranslationServer.GetLocale()}");
    }

    /// <summary>Puts the block on the ground under the crosshair in first person, the given distance away (horizontal).</summary>
    private async Task<Placed> AimedPlaceAsync(string key, float pitch, float distance)
    {
        var rig = game.ClientNode!.GetChildren().OfType<CameraRig>().First();
        if (rig.BodyMode == CameraMode.ThirdPerson)
        {
            rig.ToggleBodyMode();
            SetSun(Day(Player.PredictedFeet, Flat(Player.CameraDirection, Player.PredictedFeet)));
        }

        _pitch += pitch;
        await SettleAsync(60, 20);
        var last = Player.PredictedFeet;
        for (var i = 0; i < 20; i++)
        {
            await SettleAsync(30, 10);
            var moved = NumVector3.Distance(last, Player.PredictedFeet);
            last = Player.PredictedFeet;
            if (moved < 0.02f)
            {
                break;
            }

            GD.Print($"K630 player still moving {moved} m");
        }


        var up = TerrainMath.UpAt(Player.PredictedFeet);
        var direction = Player.CameraDirection;
        var forward = Flat(direction, Player.PredictedFeet);
        var along = NumVector3.Dot(direction, forward);
        var aimed = Player.CameraOrigin + (direction * (distance / along));
        GD.Print($"K630 aim pitch {MathF.Asin(NumVector3.Dot(direction, up))}");
        return Place(Ground(aimed + (forward * 0.5f)), forward, key);
    }

    private async Task<(NumVector3 Ground, NumVector3 Forward, NumVector3 Right)> FreeCameraSiteAsync(float halfWidth)
    {
        // Look up so that the tool preview has nothing under the crosshair, then drop the HUD: these pictures use an own camera.
        _pitch = 0.7f;
        await SettleAsync(30, 10);
        foreach (var layer in Descendants(GetTree().Root).OfType<CanvasLayer>())
        {
            layer.Visible = false;
        }

        _camera = new Camera3D
        {
            Name = "K630Camera",
            Near = 0.05f,
            Far = CameraRig.FarPlane,
            PhysicsInterpolationMode = PhysicsInterpolationModeEnum.Off,
        };
        AddChild(_camera);

        var feet = Player.PredictedFeet;
        var forward = Flat(Player.CameraDirection, feet);
        var right = NumVector3.Normalize(NumVector3.Cross(forward, TerrainMath.UpAt(feet)));

        // The flattest patch in front of the player, so that no block floats or sinks.
        var best = default(NumVector3);
        var bestSpread = float.MaxValue;
        for (var distance = 7f; distance <= 13f; distance += 1.5f)
        {
            for (var side = -6f; side <= 6f; side += 2f)
            {
                var centre = feet + (forward * distance) + (right * side);
                var low = float.MaxValue;
                var high = float.MinValue;
                for (var x = -halfWidth; x <= halfWidth; x += 1f)
                {
                    for (var z = -4f; z <= 2f; z += 1f)
                    {
                        var height = Ground(centre + (right * x) + (forward * z)).Length();
                        low = MathF.Min(low, height);
                        high = MathF.Max(high, height);
                    }
                }

                if (high - low < bestSpread)
                {
                    bestSpread = high - low;
                    best = Ground(centre);
                }
            }
        }

        GD.Print($"K630 site spread {bestSpread} m");
        return (best, forward, right);
    }

    private static NumVector3 Flat(NumVector3 direction, NumVector3 at)
    {
        var up = TerrainMath.UpAt(at);
        return NumVector3.Normalize(direction - (up * NumVector3.Dot(direction, up)));
    }

    private static Func<NumVector3, float> Day(NumVector3 ground, NumVector3 forward)
    {
        var up = TerrainMath.UpAt(ground);
        var right = NumVector3.Cross(forward, up);
        var wanted = NumVector3.Normalize((up * 0.7f) - (forward * 0.6f) + (right * 0.4f));
        return sun => NumVector3.Dot(sun, wanted);
    }

    /// <summary>Moves the client sun to the point of the day cycle with the best score.</summary>
    private void SetSun(Func<NumVector3, float> score)
    {
        const int Steps = 720;
        var best = Enumerable.Range(0, Steps).MaxBy(i =>
        {
            var angle = i * MathF.Tau / Steps;
            return score(new NumVector3(MathF.Cos(angle), 0f, -MathF.Sin(angle)));
        });

        var dayNight = game.DayNight!;
        var cycle = (ulong)dayNight.CycleTicks;
        var raw = dayNight.AppliedTick - dayNight.TickOffset;
        var target = cycle * (ulong)best / Steps;
        dayNight.TickOffset = (target + cycle - (raw % cycle)) % cycle;
    }

    private void Apply(Operation operation) => Server.Simulation.ApplyServerOperation(operation);

    private ushort BlockType(string key) =>
        Server.State.BlockTypes.TryGetId(key, out var id) ? id : throw new InvalidOperationException($"K630: no block {key}");

    private Placed Place(NumVector3 ground, NumVector3 forward, string key)
    {
        ConstructPlacement.OnTerrain(ground, forward, -TerrainMath.UpAt(ground), out var origin, out var rotation);
        var id = Server.State.EntityIds.PeekNext();
        Apply(new ConstructCreateOp(
            id, FrameRef.Of(Player.Planet), origin, rotation, new CellPos(0, 0, 0), BlockState.Create(BlockType(key), 0)));
        return new Placed(id, origin, rotation);
    }

    private void SetBlock(Placed placed, int x, int y, int z, string key) =>
        Apply(new BlockSetOp(placed.Construct, new CellPos(x, y, z), BlockState.Create(BlockType(key), 0)));

    /// <summary>A stone door frame around the door column at (0, 0..1, 0).</summary>
    private void Frame(Placed door)
    {
        SetBlock(door, -1, 0, 0, Stone);
        SetBlock(door, 1, 0, 0, Stone);
        SetBlock(door, -1, 1, 0, Stone);
        SetBlock(door, 1, 1, 0, Stone);
        SetBlock(door, -1, 2, 0, Stone);
        SetBlock(door, 0, 2, 0, Stone);
        SetBlock(door, 1, 2, 0, Stone);
    }

    private ContainerId AddChest(Placed chest, string key, ushort size)
    {
        var cell = new CellPos(0, 0, 0);
        var id = Server.State.ContainerIds.PeekNext();
        Apply(new CompoundOp([
            new ContainerCreateOp(
                id, ContainerKind.Chest, ContainerHost.ConstructBlock(chest.Construct, cell), Me, ContainerAccess.Shared, size),
            new BlockEntitySetOp(chest.Construct, cell, BlockType(key), new ChestBlockState(id))]));
        return id;
    }

    private void AddItem(Horyzont.Core.Content.SurvivalContent content, ContainerId container, int slot, string key, int count)
    {
        if (!Server.State.ItemTypes.TryGetId(key, out var type) || !content.Items.TryGet(key, out var item))
        {
            throw new InvalidOperationException($"K630: no item {key}");
        }

        var capped = (ushort)Math.Min(count, item.MaxStack);
        Apply(new ItemCreateOp(new SlotRef(container, (ushort)slot), type, capped, item.MaxStack, ItemSource.Admin));
    }

    private NumVector3 Ground(NumVector3 point)
    {
        var up = TerrainMath.UpAt(point);
        var terrain = game.TerrainFactory!.Terrain!.Service;
        return terrain.Raycast(Player.Planet, point + (up * 6f), -up, 20f, out var hit)
            ? hit.Position
            : throw new InvalidOperationException($"K630: no ground under {point}");
    }

    private void Look(NumVector3 eye, NumVector3 target, float fov)
    {
        var space = game.DayNight!.FrameNodes.PlanetSpaceOf(Player.Planet);
        _camera!.Fov = fov;
        _camera.LookAtFromPosition(space.ToGodot(eye), space.ToGodot(target), space.ToGodotDirection(TerrainMath.UpAt(target)));
        _camera.Current = true;
    }

    private async Task ExpectPromptAsync(BlockPromptKind kind)
    {
        if (!await WaitAsync($"prompt {kind}", () => game.Tools!.Interaction!.Prompt is { } prompt && prompt.Kind == kind, 120))
        {
            GD.Print($"K630 feet {Player.PredictedFeet}, eye {Player.CameraOrigin}, look {Player.CameraDirection}");
            throw new TimeoutException($"K630: no prompt {kind}, got {game.Tools!.Interaction!.Prompt?.Kind.ToString() ?? "none"}");
        }
    }

    private async Task<bool> WaitAsync(string what, Func<bool> condition, int seconds)
    {
        var started = Time.GetTicksMsec();
        while (!condition())
        {
            if (Time.GetTicksMsec() - started > (ulong)seconds * 1000)
            {
                return false;
            }

            await ToSignal(GetTree(), SceneTree.SignalName.ProcessFrame);
        }

        GD.Print($"K630 {what} after {(Time.GetTicksMsec() - started) / 1000} s at {Engine.GetFramesPerSecond()} fps");
        return true;
    }

    private async Task SettleAsync(int physicsTicks, int frames)
    {
        var tick = Engine.GetPhysicsFrames() + (ulong)physicsTicks;
        var frame = Engine.GetProcessFrames() + (ulong)frames;
        while (Engine.GetPhysicsFrames() < tick || Engine.GetProcessFrames() < frame)
        {
            await ToSignal(GetTree(), SceneTree.SignalName.ProcessFrame);
        }
    }

    private async Task SaveAsync(string name)
    {
        await SettleAsync(90, 30);
        await ToSignal(RenderingServer.Singleton, RenderingServerInstance.SignalName.FramePostDraw);
        using var image = GetViewport().GetTexture().GetImage();
        var error = image.SavePng(Path.Combine(outDir, name + ".png"));
        GD.Print($"K630 SHOT {name} {image.GetWidth()}x{image.GetHeight()} {error} at {Engine.GetFramesPerSecond()} fps");
    }

    private static IEnumerable<Node> Descendants(Node node)
    {
        foreach (var child in node.GetChildren())
        {
            yield return child;
            foreach (var inner in Descendants(child))
            {
                yield return inner;
            }
        }
    }

    private sealed record Placed(EntityId Construct, NumVector3 Origin, NumQuaternion Rotation)
    {
        public NumVector3 Local(float x, float y, float z) => Origin + NumVector3.Transform(new NumVector3(x, y, z), Rotation);
    }
}
