using System.Globalization;

using GdUnit4;

using Horyzont.Client.Inventory;
using Horyzont.Client.Props;
using Horyzont.Client.Tools;
using Horyzont.Core.Ids;
using Horyzont.Core.Intents;
using Horyzont.Core.Items;
using Horyzont.Core.Motion;
using Horyzont.Core.Operations;
using Horyzont.Core.Props;
using Horyzont.Core.Protocol.Messages;
using Horyzont.Game.Boot;
using Horyzont.Game.Client.Character;
using Horyzont.Game.Client.Tools;
using Horyzont.Game.Planet.Props;
using Horyzont.Game.Tests.Support;
using Horyzont.Game.Tests.Tools;

using static GdUnit4.Assertions;

using NumVector3 = System.Numerics.Vector3;

namespace Horyzont.Game.Tests.Props;

/// <summary>
/// K6-31 D5, no window: the hand and the multitool hit the props of the layout V1 in a real solo game (and host game) with the real
/// terrain, the real server and the dummy renderer of a headless run. The player is put next to a prop the renderer drew and looks at
/// its foot; three presses of the hand break a rock, and the rock disappears from the drawing, the stone arrives in the inventory.
/// A harvest without room is refused with the "Inventory full" warning and the rock stays, also on a remote client of a dedicated server.
/// </summary>
[TestSuite]
public class PropsSoloTests
{
    private const string StoneKey = "core:stone";

    [TestCase(Timeout = 600000)]
    [RequireGodotRuntime]
    public async Task Solo_HandOnRock_ThreeHits_RockGoneFromDrawing_StoneInInventory()
    {
        await using var scene = EngineTestScene.Create();
        var rig = await Rig.StartAsync(scene, host: false);
        await HitRockWithTheHand(rig);
        AssertThat(await rig.Fixture.StopAsync()).IsTrue();
    }

    [TestCase(Timeout = 600000)]
    [RequireGodotRuntime]
    public async Task Host_HandOnRock_ThreeHits_RockGoneFromDrawing_StoneInInventory()
    {
        await using var scene = EngineTestScene.Create();
        var rig = await Rig.StartAsync(scene, host: true);
        await HitRockWithTheHand(rig);
        AssertThat(await rig.Fixture.StopAsync()).IsTrue();
    }

    [TestCase(Timeout = 600000)]
    [RequireGodotRuntime]
    public async Task Solo_HandOnTree_PromptsTheTier_SendsNothing()
    {
        await using var scene = EngineTestScene.Create();
        var rig = await Rig.StartAsync(scene, host: false);
        var tree = await rig.AimAtAsync(p => p.Kind is PropKindV1.Pine or PropKindV1.PineTall or PropKindV1.Broadleaf or PropKindV1.BroadleafAutumn);
        AssertThat(tree is not null).IsTrue();
        AssertThat(rig.Tools.Props!.Prompt!.Value.Kind).IsEqual(PropPromptKind.ToolTierTooLow);
        AssertThat(rig.Tools.Props.Prompt!.Value.RequiredTier).IsEqual(1);

        // Holding the button for a second: the hand is too weak, so nothing is sent, nothing is dug (the hand has no terrain tool) and the tree stands.
        var versions = rig.Composition.Server!.State.TerrainVersions.Count;
        rig.Script.Repeat = () => ToolRig.Frame(primaryHeld: true);
        await rig.Fixture.WaitUntil(() => false, 1.0);
        rig.Script.Repeat = null;
        AssertThat(rig.Replies.Count).IsEqual(0);
        AssertThat(rig.Composition.Server.State.TerrainVersions.Count).IsEqual(versions);
        AssertThat(rig.Composition.Server.State.HarvestedProps.Contains(rig.Player.Planet, tree!.Value.Id)).IsFalse();
        AssertThat(await rig.Fixture.StopAsync()).IsTrue();
    }

    [TestCase(Timeout = 600000)]
    [RequireGodotRuntime]
    public async Task Solo_MultitoolOnRock_HitsTheRockAndDoesNotDig()
    {
        await using var scene = EngineTestScene.Create();
        var rig = await Rig.StartAsync(scene, host: false);
        rig.Composition.Inventory!.Selection.SelectSlot(0); // the multitool of the start kit
        AssertThat(await rig.Fixture.WaitUntil(() => rig.Tools.Settings?.Tool == ToolKind.TerrainManipulator, 10)).IsTrue();
        var rock = await rig.AimAtAsync(p => p.Kind == PropKindV1.Rock);
        AssertThat(rock is not null).IsTrue();
        var versions = rig.Composition.Server!.State.TerrainVersions.Count;
        rig.Script.Repeat = () => ToolRig.Frame(primaryHeld: true);
        var gone = await rig.Fixture.WaitUntil(() => rig.Composition.Server.State.HarvestedProps.Contains(rig.Player.Planet, rock!.Value.Id), 30);
        rig.Script.Repeat = null;
        AssertThat(gone).IsTrue();

        // Tier 1 on a tier 0 rock deals 2 damage per hit: two hits, not three. And the ground under it was not dug.
        AssertThat(rig.Replies.Count(r => r.Reason == RejectReason.None) >= 2).IsTrue();
        AssertThat(rig.Composition.Server.State.TerrainVersions.Count).IsEqual(versions);
        AssertThat(await rig.Fixture.StopAsync()).IsTrue();
    }

    [TestCase(Timeout = 600000)]
    [RequireGodotRuntime]
    public async Task Solo_HarvestWithoutRoom_RefusedWithOneWarning_RockStays()
    {
        await using var scene = EngineTestScene.Create();
        var rig = await Rig.StartAsync(scene, host: false);
        await HarvestUntilTheBagIsFull(rig);
        AssertThat(await rig.Fixture.StopAsync()).IsTrue();
    }

    [TestCase(Timeout = 600000)]
    [RequireGodotRuntime]
    public async Task Remote_HarvestWithoutRoom_RefusedWithOneWarning_RockStays()
    {
        await using var scene = EngineTestScene.Create();
        var rig = await Rig.StartRemoteAsync(scene);
        AssertThat(rig.Composition.PropStates is SharedPropStates).IsFalse();
        await HarvestUntilTheBagIsFull(rig);
        AssertThat(await rig.Fixture.StopAsync()).IsTrue();
        AssertThat(await rig.Server!.StopAsync()).IsTrue();
    }

    // Room for three stones, two stones a rock: the first rock fits, the second does not and stays.
    private static async Task HarvestUntilTheBagIsFull(Rig rig)
    {
        var inventory = rig.Composition.Inventory!;
        inventory.Selection.SelectSlot(0); // the multitool of the start kit: two hits break a rock
        AssertThat(await rig.Fixture.WaitUntil(() => rig.Tools.Settings?.Tool == ToolKind.TerrainManipulator, 10)).IsTrue();
        var stoneAfter = await rig.FillInventoryAsync(stoneRoom: 3) - 1;
        var planet = rig.Player.Planet;

        var first = await rig.AimAtAsync(p => p.Kind == PropKindV1.Rock);
        AssertThat(first is not null).IsTrue();
        var drawn = rig.Renderer.InstanceCount(planet, first!.Value.Id.Region);
        rig.Script.Repeat = () => ToolRig.Frame(primaryHeld: true);
        AssertThat(await rig.Fixture.WaitUntil(() => rig.Replies.Any(r => r.AppliedOpId.Value > 0), 30)).IsTrue();
        rig.Script.Repeat = null;
        AssertThat(await rig.Fixture.WaitUntil(() => rig.StoneCount() == stoneAfter, 20)).IsTrue();
        AssertThat(await rig.Fixture.WaitUntil(() => rig.Renderer.InstanceCount(planet, first.Value.Id.Region) == drawn - 1, 20)).IsTrue();
        AssertThat(rig.Refused.Count).IsEqual(0);
        AssertThat(inventory.Feed.Active.Any(t => t.Kind == PickupToastKind.InventoryFull)).IsFalse();

        var second = await rig.AimAtAsync(p => p.Kind == PropKindV1.Rock);
        AssertThat(second is not null).IsTrue();
        var id = second!.Value.Id;
        drawn = rig.Renderer.InstanceCount(planet, id.Region);
        rig.Replies.Clear();

        // Hold on well past the first refusal: the hits go on and the one warning stays.
        rig.Script.Repeat = () => ToolRig.Frame(primaryHeld: true);
        AssertThat(await rig.Fixture.WaitUntil(() => rig.Replies.Count(r => r.Reason == RejectReason.InventoryFull) >= 3, 30)).IsTrue();
        rig.Script.Repeat = null;

        // The warning comes with each refusing reply, never before.
        var refusing = rig.Replies.Select((reply, index) => (reply.Reason, index)).Where(r => r.Reason == RejectReason.InventoryFull).Select(r => r.index);
        AssertThat(string.Join(',', rig.Refused)).IsEqual(string.Join(',', refusing));
        AssertThat(inventory.Feed.Active.Count(t => t.Kind == PickupToastKind.InventoryFull)).IsEqual(1);
        var progress = rig.Tools.Props!.AimedProgress!.Value;
        AssertThat(progress.Hits).IsEqual(progress.Total - 1);
        AssertThat(rig.Replies.Any(r => r.AppliedOpId.Value > 0)).IsFalse();
        AssertThat(rig.ServerHarvested(id)).IsFalse();
        AssertThat(rig.Composition.PropStates!.IsHarvested(planet, id)).IsFalse();
        AssertThat(rig.Renderer.InstanceCount(planet, id.Region)).IsEqual(drawn);
        AssertThat(rig.StoneCount()).IsEqual(stoneAfter);
    }

    private static async Task HitRockWithTheHand(Rig rig)
    {
        var state = rig.Composition.Server!.State;
        var planet = rig.Player.Planet;
        // The server runs in this process, so the client reads the world itself (D18), not messages.
        AssertThat(rig.Composition.PropStates is SharedPropStates).IsTrue();
        var rock = await rig.AimAtAsync(p => p.Kind == PropKindV1.Rock);
        AssertThat(rock is not null).IsTrue();
        AssertThat(rig.Tools.Props!.Prompt!.Value.Kind).IsEqual(PropPromptKind.BreakRock);
        var id = rock!.Value.Id;
        var region = id.Region;
        var before = rig.Renderer.InstanceCount(planet, region);
        AssertThat(before > 0).IsTrue();
        AssertThat(rig.Composition.PropStates!.IsHarvested(planet, id)).IsFalse();
        var stone = rig.StoneCount();

        // Hold the button: three hits at four a second.
        rig.Script.Repeat = () => ToolRig.Frame(primaryHeld: true);
        AssertThat(await rig.Fixture.WaitUntil(() => state.HarvestedProps.Contains(planet, id), 30)).IsTrue();
        rig.Script.Repeat = null;

        // The rock is a world fact now; the view of the client, the drawing and the inventory follow.
        AssertThat(rig.Composition.PropStates.IsHarvested(planet, id)).IsTrue();
        AssertThat(await rig.Fixture.WaitUntil(() => rig.Renderer.InstanceCount(planet, region) == before - 1, 20)).IsTrue();
        AssertThat(await rig.Fixture.WaitUntil(() => rig.StoneCount() == stone + 2, 20)).IsTrue();

        // Two hits were accepted without an operation, the third carried the harvest.
        AssertThat(rig.Replies.Count).IsEqual(3);
        AssertThat(rig.Replies[0].Reason).IsEqual(RejectReason.None);
        AssertThat(rig.Replies[0].AppliedOpId.Value).IsEqual(0UL);
        AssertThat(rig.Replies[1].AppliedOpId.Value).IsEqual(0UL);
        AssertThat(rig.Replies[2].AppliedOpId.Value > 0UL).IsTrue();
    }

    private sealed class Rig
    {
        private Rig(ModeFixture fixture, ModeFixture? server)
        {
            Fixture = fixture;
            Server = server;
            Composition = fixture.Composition;
            Tools = Composition.Tools ?? Composition.RemoteTools!;
            Player = Composition.LocalPlayer!;
            Renderer = Composition.PropRenderer!;
            Tools.InputSource = Script;
        }

        public ModeFixture Fixture { get; }

        /// <summary>The dedicated server of a remote client; null when the server runs inside the client's composition.</summary>
        public ModeFixture? Server { get; }

        public GameComposition Composition { get; }

        private GameComposition ServerSide => Server?.Composition ?? Composition;

        public ToolNode Tools { get; }

        public LocalPlayer Player { get; }

        public PropRenderer Renderer { get; }

        public ToolRig.ScriptedTools Script { get; } = new();

        public List<IntentReply> Replies { get; } = [];

        /// <summary>For every refusal warning, the number of replies answered before the one that raised it.</summary>
        public List<int> Refused { get; } = [];

        public static async Task<Rig> StartAsync(EngineTestScene scene, bool host)
        {
            var dir = ModeFixture.NewDirectory();
            var common = new[] { "--data-dir", dir, "--profile", Path.Combine(dir, "profile.json"), "--world", Guid.NewGuid().ToString() };
            var mode = host
                ? new[] { "--host", "--bind", "127.0.0.1", "--port", ModeFixture.NextPort().ToString(CultureInfo.InvariantCulture) }
                : new[] { "--solo" };
            return await ReadyAsync(await ModeFixture.StartRenderedAsync(scene, dir, false, [.. mode, .. common]), null);
        }

        public static async Task<Rig> StartRemoteAsync(EngineTestScene scene)
        {
            var serverDir = ModeFixture.NewDirectory();
            var clientDir = ModeFixture.NewDirectory();
            var port = ModeFixture.NextPort();
            var config = Path.Combine(serverDir, "server.json");
            File.WriteAllText(config, ModeFixture.SimpleConfig(port));
            var server = await ModeFixture.StartWithCharactersAsync(scene, serverDir, false, false, "--server", "--config", config, "--data-dir", serverDir);
            var client = await ModeFixture.StartRenderedAsync(
                scene, clientDir, false, "--connect", "127.0.0.1:" + port.ToString(CultureInfo.InvariantCulture), "--profile", Path.Combine(clientDir, "profile.json"));
            return await ReadyAsync(client, server);
        }

        private static async Task<Rig> ReadyAsync(ModeFixture fixture, ModeFixture? server)
        {
            if (fixture.StartExit is not null || !await fixture.WaitInGame(120) || !await fixture.WaitUntil(() => fixture.Composition.LocalPlayer!.IsActive, 180))
            {
                throw new InvalidOperationException("The game did not reach the playing state.");
            }

            var rig = new Rig(fixture, server);
            if (!await fixture.WaitTerrainIdle())
            {
                throw new InvalidOperationException("The terrain did not settle.");
            }

            // Look at the ground a couple of metres ahead (the foot of a prop 2 m away), once; the pitch stays.
            var pitched = false;
            rig.Player.InputSource = new ToolRig.Scripted(_ =>
            {
                if (pitched)
                {
                    return LocalInputSample.None;
                }

                pitched = true;
                return new LocalInputSample(0f, 0f, InputButtons.None, 0f, LookAtFootRadians);
            });

            // The hand: the empty last slot of the hotbar (the multitool of the start kit is in the first).
            rig.Composition.Inventory!.Selection.SelectSlot(9);
            rig.Tools.IntentAnswered += (reply, _) => rig.Replies.Add(reply);
            rig.Tools.HarvestRefused += () => rig.Refused.Add(rig.Replies.Count);
            if (!await fixture.WaitUntil(() => rig.Renderer.BuiltRegions >= 30 && rig.Renderer.PendingJobs == 0, 120)
                || !await fixture.WaitUntil(() => rig.Tools.Controller is not null, 30))
            {
                throw new InvalidOperationException("The props were not drawn.");
            }

            return rig;
        }

        /// <summary>Pitch that puts the eye ray through the foot of a prop 2 m ahead (the eye is about 1.6 m up).</summary>
        public const float LookAtFootRadians = -0.58f;

        public bool ServerHarvested(PropId id) => ServerSide.Server!.State.HarvestedProps.Contains(Player.Planet, id);

        public int StoneCount() =>
            Composition.Inventory!.Inventory.TryGetTypeId(StoneKey, out var type) ? Composition.Inventory.Inventory.CountOf(type) : 0;

        /// <summary>
        /// Fills every empty slot of the bag and the hotbar on the server, the first with a stone stack short of <paramref name="stoneRoom"/>
        /// items and the rest with full wood stacks. Returns the stone count of a full stack.
        /// </summary>
        public async Task<int> FillInventoryAsync(int stoneRoom)
        {
            var inventory = Composition.Inventory!.Inventory;
            AssertThat(await Fixture.WaitUntil(() => inventory.Bag is not null && inventory.Hotbar is not null, 30)).IsTrue();
            AssertThat(inventory.TryGetTypeId(StoneKey, out var stone)).IsTrue();
            AssertThat(inventory.TryGetTypeId("core:wood", out var wood)).IsTrue();
            AssertThat(inventory.TryGetDef(stone, out var stoneDef)).IsTrue();
            AssertThat(inventory.TryGetDef(wood, out var woodDef)).IsTrue();
            var empty = new[] { inventory.Hotbar!, inventory.Bag! }
                .SelectMany(c => c.Slots.Select((stack, slot) => (stack, At: new SlotRef(c.Id, (ushort)slot))))
                .Where(s => s.stack.IsEmpty).Select(s => s.At).ToList();
            var simulation = ServerSide.Server!.Simulation;
            simulation.ApplyServerOperation(
                new ItemCreateOp(empty[0], stone, (ushort)(stoneDef!.MaxStack - stoneRoom), stoneDef.MaxStack, ItemSource.Admin));
            foreach (var slot in empty.Skip(1))
            {
                simulation.ApplyServerOperation(new ItemCreateOp(slot, wood, woodDef!.MaxStack, woodDef.MaxStack, ItemSource.Admin));
            }

            AssertThat(await Fixture.WaitUntil(() => !inventory.Hotbar!.Slots.Concat(inventory.Bag!.Slots).Any(s => s.IsEmpty), 30)).IsTrue();
            return stoneDef.MaxStack;
        }

        /// <summary>
        /// Puts the player 2 m in front of a prop that fits the predicate, facing it, and waits for the hint; tries the nearest candidates in
        /// turn (a slope or a neighbour may hide the foot of one). Returns the prop that is aimed at, or null.
        /// </summary>
        public async Task<PropInstance?> AimAtAsync(Func<PropInstance, bool> fits)
        {
            var planet = Player.Planet;
            var found = new List<PropInstance>();
            Renderer.CollectInSphere(planet, Player.PredictedFeet, 90f, found);
            var states = Composition.PropStates!;
            var candidates = found.Where(p => fits(p) && !states.IsHarvested(planet, p.Id))
                .OrderBy(p => NumVector3.Distance(p.Anchor, Player.PredictedFeet)).Take(15).ToList();
            var characters = ServerSide.ServerCharacters!;
            var self = Composition.Client!.Hello!.YourPlayer;
            foreach (var prop in candidates)
            {
                // Face the prop: the camera direction is kept (the yaw is the client's), the player stands 2 m before the prop along it.
                var up = NumVector3.Normalize(prop.Anchor);
                var forward = Player.CameraDirection - (up * NumVector3.Dot(Player.CameraDirection, up));
                if (forward.LengthSquared() < 1e-4f)
                {
                    continue;
                }

                forward = NumVector3.Normalize(forward);
                var direction = NumVector3.Normalize(prop.Anchor - (forward * 2f));
                if (!ServerSide.TerrainFactory!.Terrain!.Service.TrySampleGeneratedSurface(planet, direction, out var radius))
                {
                    continue;
                }

                var body = characters.GetNode<Horyzont.Game.Character.PlayerBody>($"Body_{self.Value}");
                body.Place(direction * (radius + 0.3f), NumVector3.Zero, body.BodyRotation, MovementMode.Walking, false);

                // A remote client learns about the move from the next snapshots and then loads the ground there; a slow machine needs a while.
                await Fixture.WaitUntil(() => NumVector3.Distance(Player.PredictedFeet, prop.Anchor) < 3.5f, 10);
                await Fixture.WaitTerrainIdle(10, 30);
                var tick = Tools.Ticks + 60;
                await Fixture.WaitUntil(() => Tools.Ticks >= tick, 20);
                if (Tools.Props?.Prompt is { } prompt && Tools.Props.HasTarget && NumVector3.Distance(Player.PredictedFeet, prop.Anchor) < 3.5f
                    && prompt.Prop == prop.Kind)
                {
                    return prop;
                }
            }

            return null;
        }
    }
}
