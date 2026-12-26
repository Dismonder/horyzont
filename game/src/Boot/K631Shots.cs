using Godot;

using Horyzont.Client;
using Horyzont.Client.Tools;
using Horyzont.Core.Ids;
using Horyzont.Core.Items;
using Horyzont.Core.Motion;
using Horyzont.Core.Operations;
using Horyzont.Core.Props;
using Horyzont.Core.World.Terrain;
using Horyzont.Game.Client.Character;
using Horyzont.Game.Client.Tools;
using Horyzont.Game.Frames;
using Horyzont.Server;

using NumVector3 = System.Numerics.Vector3;

namespace Horyzont.Game.Boot;

/// <summary>
/// Temporary screenshot driver of package K6-31 (CI only, never merged). The environment variable K631_SHOT picks the scene and
/// K631_OUT the output folder. The player is moved on the server, the tools get the input of a player, the pictures are the real viewport.
/// </summary>
public sealed partial class K631Shots(GameComposition game, string shot, string outDir) : Node, IToolInputSource, ILocalInputSource
{
    private readonly HashSet<PropId> _visited = [];
    private Camera3D? _camera;
    private float _yaw;
    private float _pitch;
    private float _yawSign = 1f;
    private bool _hold;
    private bool _wasHeld;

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
        var pressed = _hold && !_wasHeld;
        _wasHeld = _hold;
        return default(ToolInputFrame) with { PrimaryPressed = pressed, PrimaryHeld = _hold };
    }

    public override void _Ready() => _ = RunAsync();

    private async Task RunAsync()
    {
        try
        {
            // One software frame of the world takes about 10 s; only the frames of a picture draw it.
            GetViewport().Disable3D = true;
            await StartSceneAsync();
            GD.Print("K631 DONE");
        }
        catch (Exception exception)
        {
            GD.PrintErr($"K631 FAILED: {exception}");
        }

        GetTree().Root.PropagateNotification((int)NotificationWMCloseRequest);
    }

    private async Task StartSceneAsync()
    {
        var ready = await WaitAsync(
            "world",
            () => game.Server is { RuntimeState: ServerRuntimeState.Running } server
                && game.LocalPlayer is { IsActive: true }
                && game.Tools?.Props is not null
                && server.State.Players.All.Count == 1
                && server.State.Containers.TryGetOfPlayer(Me, ContainerKind.PlayerBag, out _),
            600);
        if (!ready)
        {
            throw new TimeoutException("K631: the world did not start");
        }

        Player.InputSource = this;
        game.Tools!.InputSource = this;
        foreach (var help in Descendants(GetTree().Root).OfType<HelpOverlay>())
        {
            help.Visible = false; // the developer help text; a player hides it with F1
        }

        await SettleAsync(600, 120);
        if (!await WaitAsync("props", () => game.PropRenderer is { BuiltRegions: >= 30, PendingJobs: 0 }, 600))
        {
            throw new TimeoutException("K631: the props were not drawn");
        }

        var rig = game.ClientNode!.GetChildren().OfType<CameraRig>().First();
        if (rig.BodyMode == CameraMode.ThirdPerson)
        {
            rig.ToggleBodyMode();
        }

        await SettleAsync(60, 20);
        switch (shot)
        {
            case "tree":
                await TreeAsync();
                break;
            case "rock":
                await RockAsync();
                break;
            case "crystals":
                await CrystalsAsync();
                break;
            case "regrow":
                await RegrowAsync();
                break;
            case "view":
                await ViewAsync();
                break;
            default:
                throw new InvalidOperationException($"K631: unknown shot {shot}");
        }
    }

    private static bool IsTree(PropKindV1 kind) => kind is PropKindV1.Pine or PropKindV1.Broadleaf or PropKindV1.BroadleafAutumn;

    private async Task TreeAsync()
    {
        Select(9); // the hand
        var tree = await GoToAsync(IsTree, 5.5f, 2.2f, 0.75f, 1.05f);
        await SaveAsync("tree-hand-tier");
        await ManipulatorAsync();
        await SaveAsync("tree-prompt");

        _hold = true;
        var hit = await WaitAsync("three hits", () => game.Tools!.Props!.AimedProgress is { Hits: >= 3 }, 600);
        _hold = false;
        GD.Print($"K631 progress {(hit ? game.Tools!.Props!.AimedProgress?.ToString() : "none")}");
        await SaveAsync("tree-hit");

        FreezeToasts();
        await HarvestAsync(tree);
        await SaveAsync("tree-after");

        // A hole beside another tree: the anchor stays outside the dig sphere, so the tree has to stand on solid ground.
        var second = await GoToAsync(IsTree, 6f, 1.5f, 0.75f, 1.05f);
        await SaveAsync("dig-before");
        var up = TerrainMath.UpAt(second.Anchor);
        var right = NumVector3.Normalize(NumVector3.Cross(Flat(Player.CameraDirection, Player.PredictedFeet), up));
        await AimAsync(Ground(second.Anchor + (right * 2.3f)));
        GD.Print($"K631 dig prompt {game.Tools!.Props!.Prompt?.Kind.ToString() ?? "none"}, tool {game.Tools.Settings?.Tool}");
        _hold = true;
        await SettleAsync(60, 8);
        _hold = false;
        await AimAsync(second.Anchor + (up * 0.6f) + (right * 1.2f));
        GD.Print($"K631 tree beside the hole removed: {game.PropStates!.IsHarvested(Player.Planet, second.Id)}");
        await SaveAsync("dig-after");
    }

    private async Task RegrowAsync()
    {
        await ManipulatorAsync();
        var tree = await GoToAsync(IsTree, 5.5f, 2.2f, 0.75f, 1.05f);
        await HarvestAsync(tree);

        // The regrowth scheduler of the server applies this operation after PropDef.RegrowSeconds.
        Apply(new PropRegrowOp(Player.Planet, tree.Id));
        if (!await WaitAsync("regrown", () => !game.PropStates!.IsHarvested(Player.Planet, tree.Id) && game.PropRenderer!.PendingJobs == 0, 120))
        {
            throw new TimeoutException("K631: the tree did not come back");
        }

        await SettleAsync(240, 12);
        await SaveAsync("tree-regrown");
    }

    private async Task RockAsync()
    {
        await ManipulatorAsync();
        var rock = await GoToAsync(kind => kind == PropKindV1.Rock, 2.6f, 0.25f, 1.1f, 1.6f);
        await FillInventoryAsync();
        await SaveAsync("rock-before-full");
        FreezeToasts();
        await HarvestAsync(rock);
        await SaveAsync("rock-after-full");

        await GoToAsync(kind => kind == PropKindV1.Boulder, 4.5f, 0.7f, 0.8f, 1.5f);
        await SaveAsync("boulder-prompt");
    }

    private async Task CrystalsAsync()
    {
        await ManipulatorAsync();
        var crystals = await GoToAsync(kind => kind == PropKindV1.Crystals, 3f, 0.5f, 1.0f, 1.8f);
        await SaveAsync("crystals-before");
        FreezeToasts();
        await HarvestAsync(crystals);
        await SaveAsync("crystals-after");

        var inventory = game.Inventory!.Inventory;
        var free = inventory.Bag!.Slots.Select((stack, slot) => (stack, slot)).Where(s => s.stack.IsEmpty).Select(s => s.slot).ToList();
        var loot = new[] { ("core:wood", 23), ("core:fiber", 14), ("core:stone", 40) };
        for (var i = 0; i < loot.Length && i < free.Count; i++)
        {
            AddItem(inventory.Bag.Id, free[i], loot[i].Item1, loot[i].Item2);
        }

        await SettleAsync(60, 10);
        game.Inventory!.Clock = static () => (long)Time.GetTicksMsec();
        await SettleAsync(90, 20);
        game.Inventory.Open();
        if (!await WaitAsync("inventory", () => game.Inventory is { IsOpen: true }, 60))
        {
            throw new TimeoutException("K631: the inventory did not open");
        }

        await SaveAsync("inventory");
    }

    private async Task ViewAsync()
    {
        Select(9); // the hand cuts bushes
        await GoToAsync(kind => kind == PropKindV1.Bush, 3f, 0.6f, 0.9f, 1.4f);
        await SaveAsync("bush-prompt");

        var feet = Player.PredictedFeet;
        var up = TerrainMath.UpAt(feet);
        var forward = Flat(Player.CameraDirection, feet);
        SetSun(Day(feet, forward));
        await AimAsync(Player.CameraOrigin + (forward * 100f));
        await SaveAsync("forest-near");

        foreach (var layer in Descendants(GetTree().Root).OfType<CanvasLayer>())
        {
            layer.Visible = false;
        }

        _camera = new Camera3D { Name = "K631Camera", Near = 0.5f, Far = CameraRig.FarPlane, PhysicsInterpolationMode = PhysicsInterpolationModeEnum.Off };
        AddChild(_camera);
        var eye = feet + (up * 60f);
        Look(eye, eye + (forward * 100f) - (up * 18f), 65f);
        await SaveAsync("forest-horizon");
    }

    private void Select(int slot)
    {
        game.Inventory!.Selection.SelectSlot(slot);
        game.Inventory.Refresh(); // what a number key does, so the hotbar follows
    }

    private async Task ManipulatorAsync()
    {
        Select(0); // the multitool of the start kit
        if (!await WaitAsync("manipulator", () => game.Tools!.Settings?.Tool == ToolKind.TerrainManipulator, 120))
        {
            throw new TimeoutException("K631: no manipulator");
        }

        await SettleAsync(30, 8);
    }

    /// <summary>
    /// Puts the player in front of a prop (the yaw of the camera is kept), aims at its body and waits for the hint; the least cluttered
    /// candidates near by are tried in turn.
    /// </summary>
    private async Task<PropInstance> GoToAsync(Func<PropKindV1, bool> kind, float distance, float aimHeight, float minScale, float maxScale)
    {
        var planet = Player.Planet;
        var all = new List<PropInstance>();
        game.PropRenderer!.CollectInSphere(planet, Player.PredictedFeet, 380f, all);
        var here = Player.PredictedFeet;
        var fitting = all
            .Where(p => kind(p.Kind) && p.Scale >= minScale && p.Scale <= maxScale && !_visited.Contains(p.Id)
                && !game.PropStates!.IsHarvested(planet, p.Id))
            .ToList();
        var near = fitting.Where(p => NumVector3.Distance(p.Anchor, here) < 130f).ToList();
        GD.Print($"K631 props {all.Count}, fitting {fitting.Count}, near {near.Count}");
        var terrain = game.TerrainFactory!.Terrain!.Service;
        var look = Player.CameraDirection;
        var candidates = (near.Count > 0 ? near : fitting)
            .Select(p =>
            {
                var forward = Flat(look, p.Anchor);
                var stand = p.Anchor - (forward * distance);
                var direction = NumVector3.Normalize(stand);
                var flat = terrain.TrySampleGeneratedSurface(planet, direction, out var radius) && MathF.Abs(radius - p.Anchor.Length()) < 0.6f;
                var clutter = all.Count(other => other.Id != p.Id && DistanceToSegment(other.Anchor, stand, p.Anchor) < 3f);
                return (Prop: p, Feet: direction * (radius + 0.3f), Flat: flat, Clutter: clutter);
            })
            .Where(c => c.Flat)
            .OrderBy(c => c.Clutter)
            .ThenBy(c => NumVector3.Distance(c.Prop.Anchor, here))
            .Take(8)
            .ToList();

        var characters = game.ServerCharacters!;
        var self = game.Client!.Hello!.YourPlayer;
        foreach (var (prop, feet, _, clutter) in candidates)
        {
            _visited.Add(prop.Id);
            var body = characters.GetNode<Horyzont.Game.Character.PlayerBody>($"Body_{self.Value}");
            body.Place(feet, NumVector3.Zero, body.BodyRotation, MovementMode.Walking, false);
            await StandStillAsync();
            SetSun(Day(Player.PredictedFeet, Flat(Player.CameraDirection, Player.PredictedFeet)));
            await AimAsync(prop.Anchor + (prop.Up * (aimHeight * prop.Scale)));
            await SettleAsync(30, 8);
            var prompt = game.Tools!.Props!.Prompt;
            GD.Print($"K631 {prop.Kind} x{prop.Scale} clutter {clutter} at {NumVector3.Distance(Player.PredictedFeet, prop.Anchor)} m, "
                + $"prompt {prompt?.Kind.ToString() ?? "none"} {prompt?.Prop.ToString()}");
            if (prompt is { } aimed && aimed.Prop == prop.Kind)
            {
                return prop;
            }
        }

        throw new InvalidOperationException($"K631: no prop to aim at among {candidates.Count} candidates");
    }

    private static float DistanceToSegment(NumVector3 point, NumVector3 from, NumVector3 to)
    {
        var axis = to - from;
        var t = Math.Clamp(NumVector3.Dot(point - from, axis) / axis.LengthSquared(), 0f, 1f);
        return NumVector3.Distance(point, from + (axis * t));
    }

    private async Task StandStillAsync()
    {
        await SettleAsync(90, 20);
        var last = Player.PredictedFeet;
        for (var i = 0; i < 40; i++)
        {
            await SettleAsync(30, 8);
            var moved = NumVector3.Distance(last, Player.PredictedFeet);
            last = Player.PredictedFeet;
            if (moved < 0.02f && game.PropRenderer!.PendingJobs == 0)
            {
                return;
            }
        }

        GD.Print("K631 the player did not stop");
    }

    /// <summary>Turns the first person view until the crosshair is on the target; the sign of the yaw input is found by trying.</summary>
    private async Task AimAsync(NumVector3 target)
    {
        for (var i = 0; i < 8; i++)
        {
            var (yaw, pitch) = AimError(target);
            if (MathF.Abs(yaw) < 0.02f && MathF.Abs(pitch) < 0.02f)
            {
                return;
            }

            _yaw = yaw * _yawSign;
            _pitch = pitch;
            await SettleAsync(30, 8);
            if (MathF.Abs(AimError(target).Yaw) > MathF.Abs(yaw) + 0.01f)
            {
                _yawSign = -_yawSign;
            }
        }

        var error = AimError(target);
        GD.Print($"K631 aim left at yaw {error.Yaw} pitch {error.Pitch}");
    }

    private (float Yaw, float Pitch) AimError(NumVector3 target)
    {
        var eye = Player.CameraOrigin;
        var up = TerrainMath.UpAt(eye);
        var look = Player.CameraDirection;
        var to = NumVector3.Normalize(target - eye);
        var from = Flat(look, eye);
        var wanted = Flat(to, eye);
        var yaw = MathF.Atan2(NumVector3.Dot(NumVector3.Cross(from, wanted), up), NumVector3.Dot(from, wanted));
        return (yaw, MathF.Asin(NumVector3.Dot(to, up)) - MathF.Asin(NumVector3.Dot(look, up)));
    }

    // The toasts live 3 s and software rendering makes about one frame a second, so their clock stands still for the picture.
    private void FreezeToasts()
    {
        var now = (long)Time.GetTicksMsec();
        game.Inventory!.Clock = () => now;
    }

    private async Task HarvestAsync(PropInstance prop)
    {
        _hold = true;
        var gone = await WaitAsync("harvest", () => game.PropStates!.IsHarvested(Player.Planet, prop.Id), 900);
        await SettleAsync(60, 1);
        _hold = false;
        if (!gone)
        {
            throw new TimeoutException($"K631: {prop.Kind} was not harvested");
        }

        await SettleAsync(60, 12);
    }

    private async Task FillInventoryAsync()
    {
        var inventory = game.Inventory!.Inventory;
        if (!await WaitAsync("containers", () => inventory.Bag is not null && inventory.Hotbar is not null, 60))
        {
            throw new TimeoutException("K631: no containers");
        }

        foreach (var container in new[] { inventory.Hotbar!, inventory.Bag! })
        {
            foreach (var slot in container.Slots.Select((stack, slot) => (stack, slot)).Where(s => s.stack.IsEmpty).Select(s => s.slot).ToList())
            {
                AddItem(container.Id, slot, "core:wood", ushort.MaxValue);
            }
        }

        if (!await WaitAsync("full", () => !inventory.Hotbar!.Slots.Concat(inventory.Bag!.Slots).Any(s => s.IsEmpty), 60))
        {
            throw new TimeoutException("K631: the inventory did not fill");
        }
    }

    private void AddItem(ContainerId container, int slot, string key, int count)
    {
        var inventory = game.Inventory!.Inventory;
        if (!inventory.TryGetTypeId(key, out var type) || !inventory.TryGetDef(type, out var def))
        {
            throw new InvalidOperationException($"K631: no item {key}");
        }

        var capped = (ushort)Math.Min(count, def!.MaxStack);
        Apply(new ItemCreateOp(new SlotRef(container, (ushort)slot), type, capped, def.MaxStack, ItemSource.Admin));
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

    private NumVector3 Ground(NumVector3 point)
    {
        var up = TerrainMath.UpAt(point);
        var terrain = game.TerrainFactory!.Terrain!.Service;
        return terrain.Raycast(Player.Planet, point + (up * 6f), -up, 20f, out var hit)
            ? hit.Position
            : throw new InvalidOperationException($"K631: no ground under {point}");
    }

    private void Look(NumVector3 eye, NumVector3 target, float fov)
    {
        var space = game.DayNight!.FrameNodes.PlanetSpaceOf(Player.Planet);
        _camera!.Fov = fov;
        _camera.LookAtFromPosition(space.ToGodot(eye), space.ToGodot(target), space.ToGodotDirection(TerrainMath.UpAt(eye)));
        _camera.Current = true;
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

        GD.Print($"K631 {what} after {(Time.GetTicksMsec() - started) / 1000} s at {Engine.GetFramesPerSecond()} fps");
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
        await SettleAsync(90, 10);
        GetViewport().Disable3D = false;
        await SettleAsync(0, 10);
        await ToSignal(RenderingServer.Singleton, RenderingServerInstance.SignalName.FramePostDraw);
        using var image = GetViewport().GetTexture().GetImage();
        GetViewport().Disable3D = true;
        var error = image.SavePng(Path.Combine(outDir, name + ".png"));
        GD.Print($"K631 SHOT {name} {image.GetWidth()}x{image.GetHeight()} {error} at {Engine.GetFramesPerSecond()} fps");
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
}
