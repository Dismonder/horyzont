using Godot;

using Horyzont.Client;
using Horyzont.Client.Blocks;
using Horyzont.Client.Props;
using Horyzont.Client.Session;
using Horyzont.Client.Ships;
using Horyzont.Client.Tools;
using Horyzont.Core.Content;
using Horyzont.Core.Ids;
using Horyzont.Core.Intents;
using Horyzont.Core.Operations;
using Horyzont.Core.Protocol;
using Horyzont.Core.Protocol.Messages;
using Horyzont.Core.Simulation;
using Horyzont.Core.World.Blocks;
using Horyzont.Core.World.Terrain;
using Horyzont.Game.Client.Inventory;
using Horyzont.Game.Frames;
using Horyzont.Net.Session;
using Horyzont.Server;

using Microsoft.Extensions.Logging;

using NumVector3 = System.Numerics.Vector3;

namespace Horyzont.Game.Client.Tools;

/// <summary>
/// The tools of the local player of a solo or host process (K2-13), a child of <c>/Root/Client</c>: it turns the input of a physics tick
/// into one <see cref="ToolController.Update"/> from the aim of the local player, hands the replies of the server to the
/// <see cref="PendingIntentTracker"/> and keeps the preview that the visuals draw. The controller is created when the server hello
/// arrives (its palettes come from the registries of the hello) and dropped when the session ends. The edit prediction is
/// <see cref="NoEditPrediction"/>: the terrain and the constructs are shared with the server (decision 7), so the result shows up
/// when the server has applied the operation, in the same process.
/// </summary>
public sealed partial class ToolNode : Node, IClientSessionListener
{
    /// <summary>Physics priority: after the client node (0) and the local player (10), so the aim uses the newest pose.</summary>
    public const int PhysicsPriority = 20;

    private const int ShipObserveEveryTicks = 6;

    private ClientRuntime? _client;
    private Func<ServerHello, BlockContentTable, IToolWorldView>? _views;
    private Func<IEditPrediction>? _predictionFactory;
    private IEditPrediction? _prediction;
    private ILocalPlayerView? _player;
    private GameRules _rules = new();
    private ILoggerFactory? _loggers;
    private ILogger<ToolNode>? _logger;
    private IToolWorldView? _view;
    private ShipModeSwitch? _ship;
    private BlockInteraction? _interaction;
    private readonly Dictionary<uint, (Intent Intent, bool YieldAtRisk)> _sent = [];
    private ToolKind? _hotbarTool;
    private long _tick;
    private int _accepted;
    private int _rejected;

    /// <summary>Raised on the main thread when the server answered an intent that the tracker knew (the HUD and tests listen).</summary>
    public event Action<IntentReply, PendingIntentOutcome>? IntentAnswered;

    /// <summary>Raised on the main thread when the server accepted a dig (the terrain tool in removal mode); the inventory warns when the yield did not fit.</summary>
    public event Action? DigAccepted;

    /// <summary>Raised on the main thread when an accepted hit harvested a prop whose yield did not fit the inventory (K6-31 D11).</summary>
    public event Action? HarvestYieldLost;

    /// <summary>Gets or sets the inventory whose selected hotbar slot decides the tool and whose open screen blocks the input; null without one.</summary>
    public InventoryNode? Inventory { get; set; }

    /// <summary>Gets or sets the vitals of the local player; with <see cref="SuitEnabled"/> a press with a suit refill in the selected slot refills the suit (K6-34).</summary>
    public Horyzont.Client.Survival.ClientVitals? Vitals { get; set; }

    /// <summary>Gets or sets a value indicating whether the world has hazards, so the suit refill from the hotbar is active (K6-34).</summary>
    public bool SuitEnabled { get; set; }

    /// <summary>Gets or sets where the input of each tick comes from (the keyboard and mouse reader; tests script it).</summary>
    public IToolInputSource InputSource { get; set; } = new NoToolInput();

    /// <summary>Gets the controller; null before the server hello and after the session ended.</summary>
    public ToolController? Controller { get; private set; }

    /// <summary>Gets the tracker of the intents that wait for the server; null while there is no controller.</summary>
    public PendingIntentTracker? Pending { get; private set; }

    /// <summary>Gets the view of the world that the tools aim at; null while there is no controller.</summary>
    public IToolWorldView? World => _view;

    /// <summary>
    /// Gets or sets the block definitions of the game content (mass and function by key) that the ship mode key and the developer HUD
    /// read; set before the server hello. Without it every block counts as plain and the key finds no cockpit.
    /// </summary>
    public IReadOnlyDictionary<string, BlockTypeDef>? BlockDefinitions { get; set; }

    /// <summary>Gets the ship mode key handler (K5-23); null while there is no controller.</summary>
    public ShipModeSwitch? Ship => _ship;

    /// <summary>Gets the result of the latest press of the ship mode key.</summary>
    public ShipModeToggleResult? LastShipToggle { get; private set; }

    /// <summary>Gets the physics tick of the latest press of the ship mode key (the HUD shows its result for a short time).</summary>
    public long LastShipToggleTick { get; private set; }

    /// <summary>
    /// Gets or sets the states of the functional blocks (chests, beds) that the interaction key reads: the replicated map of a remote
    /// client, the world state itself in a process that runs the server. Set with <see cref="Inventory"/> before the server hello; the
    /// key does nothing without them.
    /// </summary>
    public IBlockEntityView? BlockEntities { get; set; }

    /// <summary>Gets the interaction key handler (K6-30); null while there is no controller or no inventory.</summary>
    public BlockInteraction? Interaction => _interaction;

    /// <summary>Gets the result of the latest press of the interaction key.</summary>
    public BlockInteractionResult? LastBlockInteraction { get; private set; }

    /// <summary>
    /// Gets or sets the harvested props the prop interaction (K6-31) reads: the replicated map of a remote client, the world state itself in
    /// a process that runs the server. Set with <see cref="PropSource"/>, <see cref="PropContent"/> and <see cref="Inventory"/> before the
    /// server hello; without any of them the hand and the multitool dig as before.
    /// </summary>
    public IPropStateView? PropStates { get; set; }

    /// <summary>Gets or sets where the props around the eye come from (the drawing of the props: what the player sees is what can be hit).</summary>
    public IPropSource? PropSource { get; set; }

    /// <summary>Gets or sets the survival content whose props the interaction counts hits with; without props in it the interaction is off (D21).</summary>
    public SurvivalContent? PropContent { get; set; }

    /// <summary>Gets the prop interaction (K6-31 D19: the hand and the multitool hit props); null while there is no controller or a part is missing.</summary>
    public PropInteraction? Props => Controller?.Props;

    /// <summary>Gets the block palette of the server hello; null before it.</summary>
    public BlockPalette? Blocks { get; private set; }

    /// <summary>Gets the material palette of the server hello; null before it.</summary>
    public MaterialPalette? Materials { get; private set; }

    /// <summary>Gets the planet of the local player (the frame of <see cref="Preview"/>).</summary>
    public PlanetId Planet => _player?.Planet ?? default;

    /// <summary>Gets the space of the planet frame of <see cref="Preview"/> (through the planet node, K5-20).</summary>
    public PlanetSpace Space => FrameNodes.PlanetSpaceOf(Planet);

    /// <summary>Gets or sets the frame nodes of the client (K5-20): planet-frame values go through the planet node; null = identity.</summary>
    public FrameNodes? FrameNodes { get; set; }

    /// <summary>Gets the current tool settings (defaults before the hello).</summary>
    public ToolSettings? Settings => Controller?.Settings;

    /// <summary>Gets the preview of the latest tick.</summary>
    public ToolPreview Preview => Controller?.Preview ?? default;

    /// <summary>Gets the number of intents the server accepted since the hello.</summary>
    public int Accepted => _accepted;

    /// <summary>Gets the number of intents the server refused since the hello.</summary>
    public int Rejected => _rejected;

    /// <summary>Gets the latest answer of the server to an intent of the tools.</summary>
    public IntentReply? LastReply { get; private set; }

    /// <summary>Gets the number of physics ticks the node has run.</summary>
    public long Ticks => _tick;

    /// <summary>Gives the node its dependencies; call before it enters the tree.</summary>
    /// <param name="client">The client runtime.</param>
    /// <param name="server">The server runtime of the same process.</param>
    /// <param name="terrain">The terrain service of the server (resolved at the hello, the terrain does not exist earlier).</param>
    /// <param name="player">The local player (feet, camera).</param>
    /// <param name="rules">The rules of the game, the same as the server uses.</param>
    /// <param name="loggers">Loggers.</param>
    public void Initialize(
        ClientRuntime client, ServerRuntime server, Func<ITerrainService> terrain, ILocalPlayerView player, GameRules rules, ILoggerFactory loggers)
    {
        ArgumentNullException.ThrowIfNull(server);
        ArgumentNullException.ThrowIfNull(terrain);
        Initialize(client, (hello, content) => new GodotToolWorldView(server.State, terrain(), content, hello.YourPlayer),
            () => NoEditPrediction.Instance, player, rules, loggers);
    }

    /// <summary>Gives remote or local tools their world and prediction factories before entering the tree.</summary>
    /// <param name="client">Client runtime.</param>
    /// <param name="views">World view resolved from each server hello.</param>
    /// <param name="prediction">Prediction created for each session.</param>
    /// <param name="player">Local player view.</param>
    /// <param name="rules">Game rules.</param>
    /// <param name="loggers">Loggers.</param>
    public void Initialize(
        ClientRuntime client, Func<ServerHello, BlockContentTable, IToolWorldView> views, Func<IEditPrediction> prediction,
        ILocalPlayerView player, GameRules rules, ILoggerFactory loggers)
    {
        ArgumentNullException.ThrowIfNull(client);
        ArgumentNullException.ThrowIfNull(views);
        ArgumentNullException.ThrowIfNull(prediction);
        ArgumentNullException.ThrowIfNull(player);
        ArgumentNullException.ThrowIfNull(rules);
        ArgumentNullException.ThrowIfNull(loggers);
        _client = client;
        _views = views;
        _predictionFactory = prediction;
        _player = player;
        _rules = rules;
        _loggers = loggers;
        _logger = loggers.CreateLogger<ToolNode>();
    }

    /// <inheritdoc />
    public override void _Ready()
    {
        ProcessPhysicsPriority = PhysicsPriority;
        if (_client is null)
        {
            throw new InvalidOperationException("ToolNode.Initialize was not called before the node entered the tree.");
        }

        if (InputSource is NoToolInput && GetNodeOrNull<ToolInputReader>("Input") is { } reader)
        {
            InputSource = reader;
            if (Inventory is { } inventory)
            {
                reader.Blocked = () => inventory.IsOpen;
            }
        }

        _client.AddListener(this);
    }

    /// <inheritdoc />
    public override void _ExitTree() => _client?.RemoveListener(this);

    /// <inheritdoc />
    public void OnServerHello(ServerHello hello)
    {
        ArgumentNullException.ThrowIfNull(hello);
        var content = BlockContentTable.Create(hello.BlockTypes, BlockDefinitions ?? new Dictionary<string, BlockTypeDef>());
        _view = _views!(hello, content);
        _prediction = _predictionFactory!();
        Pending = new PendingIntentTracker(_prediction, _loggers!.CreateLogger<PendingIntentTracker>());
        Blocks = BlockPalette.FromHello(hello);
        Materials = MaterialPalette.FromHello(hello);
        _sent.Clear();
        _hotbarTool = null;
        Controller = new ToolController(
            _rules, _view, new RecordingSender(new SessionIntentSender(_client!.Session), _sent, YieldAtRisk), Pending, Blocks, Materials,
            _loggers!.CreateLogger<ToolController>());
        if (Inventory is { } eater)
        {
            // K6-33 D21: with food in the selected slot and no tool, a fresh press eats it (a prop under the crosshair has priority in the controller).
            Controller.Food = new Horyzont.Client.Survival.FoodUse(eater.Inventory, eater.Selection, eater.ToolMap, eater.Progress, eater.TryGetServerTick, tickRate: _rules.TickRate);
        }

        if (Inventory is { } refiller && Vitals is { } vitals && SuitEnabled)
        {
            Controller.SuitRefill = new Horyzont.Client.Survival.SuitRefillUse(refiller.Inventory, refiller.Selection, refiller.ToolMap, vitals);
        }

        Controller.Props = Inventory is { } held && PropStates is { } propStates && PropSource is { } propSource && PropContent is { Props.Count: > 0 } propContent
            ? new PropInteraction(new PropPicker(propSource, propStates), propStates, propContent, new HotbarHeldTool(held.Inventory, held.Selection), _rules)
            : null;
        _ship = new ShipModeSwitch(_view, new SessionIntentSender(_client.Session), Pending, content, _rules);
        _interaction = Inventory is { Chests: { } chests } && BlockEntities is { } entities
            ? new BlockInteraction(
                _view, new SessionIntentSender(_client.Session), Pending, content, entities, chests, hello.YourPlayer, _rules, Inventory.Crafting,
                Inventory.Stations)
            : null;
        LastBlockInteraction = null;
        LastShipToggle = null;
        _accepted = 0;
        _rejected = 0;
        LastReply = null;
    }

    /// <inheritdoc />
    public void OnIntentReply(IntentReply reply)
    {
        if (_prediction is IIntentReplyObserver observer)
        {
            observer.NoteReply(reply);
        }

        var known = _sent.Remove(reply.ClientSeq, out var sent);
        if (Pending is null || !Pending.OnReply(reply, out var outcome))
        {
            return;
        }

        if (known && outcome == PendingIntentOutcome.Accepted)
        {
            if (sent.Intent is TerrainToolIntent { Mode: TerrainEditMode.Remove })
            {
                DigAccepted?.Invoke();
            }
            else if (sent.YieldAtRisk && reply.AppliedOpId != OpId.None) // without an operation the hit only wore the prop down
            {
                HarvestYieldLost?.Invoke();
            }
        }

        LastReply = reply;
        if (outcome == PendingIntentOutcome.Accepted)
        {
            _accepted++;
        }
        else
        {
            _rejected++;
        }

        IntentAnswered?.Invoke(reply, outcome);
    }

    /// <inheritdoc />
    public void OnDisconnected(DisconnectCode code)
    {
        // Revert from the newest: the contract of the prediction, although NoEditPrediction has nothing to undo.
        Pending?.Clear();
        _sent.Clear();
        Controller = null;
        _ship = null;
        _interaction = null;
        Pending = null;
        _view = null;
        _prediction = null;
    }

    /// <inheritdoc />
    public override void _PhysicsProcess(double delta)
    {
        var tick = ++_tick;
        var frame = InputSource.Take();
        if (Controller is not { } controller)
        {
            return;
        }

        // The tool follows the selected hotbar slot: when the slot changes (a key, the wheel, an item moved) its tool, or none, is selected.
        if (Inventory is { } inventory && inventory.TryGetSelectedTool(out var slotTool) && slotTool != _hotbarTool)
        {
            _hotbarTool = slotTool;
            frame = frame with { SelectTool = frame.SelectTool ?? slotTool };
        }

        if (frame.RadiusSteps != 0 && controller.Settings.Tool == ToolKind.Builder)
        {
            frame = frame with { PaletteSteps = frame.RadiusSteps, RadiusSteps = 0 };
        }

        var player = _player!;
        // An aim that is not usable (default) still applies the setting steps and clears the preview; no intent is sent.
        if (_client!.Session.State != ClientState.InGame || !player.IsActive || player.CameraMode == CameraMode.DevFree)
        {
            controller.Update(frame, default, tick);
            _ship?.ClearAim();
            _interaction?.ClearAim();
            return;
        }

        var forward = NumVector3.Transform(-NumVector3.UnitZ, player.BodyRotation);
        if (!AimRayBuilder.TryBuild(player.Planet, player.PredictedFeet, player.CameraOrigin, player.CameraDirection, forward, _view!, _rules, out var ray))
        {
            controller.Update(frame, default, tick);
            _ship?.ClearAim();
            _interaction?.ClearAim();
            return;
        }

        controller.Update(frame, ray, tick);
        if (_interaction is { } interaction)
        {
            // A press is handled at once; the hint under the crosshair is refreshed at a low rate.
            if (frame.BlockInteract)
            {
                LastBlockInteraction = interaction.Interact(ray, tick);
            }

            if (tick % ShipObserveEveryTicks == 0)
            {
                interaction.Observe(ray);
            }
        }

        if (_ship is { } ship)
        {
            // The raycast for the developer HUD runs at 10 Hz; a press of the key is handled at once.
            if (frame.ShipModeToggle)
            {
                LastShipToggle = ship.Toggle(ray, tick);
                LastShipToggleTick = tick;
            }

            if (tick % ShipObserveEveryTicks == 0)
            {
                ship.Observe(ray);
            }
        }
    }

    // Judged when the hit leaves: at the reply the inventory may already hold the harvest.
    // shortcut: two harvests in flight at once are judged against the same inventory; an exact answer needs the server to report the loss (protocol).
    private bool YieldAtRisk(Intent intent) =>
        intent is PropHitIntent && Inventory is { } held && Controller?.Props?.AimedYield is { } yield && !held.Inventory.HasRoomFor(yield);

    /// <summary>Remembers each intent by its sequence number, to know what a reply answers.</summary>
    private sealed class RecordingSender(IIntentSender inner, Dictionary<uint, (Intent Intent, bool YieldAtRisk)> sent, Func<Intent, bool> yieldAtRisk)
        : IIntentSender
    {
        private const int MaxRemembered = 64;

        public bool CanSend => inner.CanSend;

        public uint Submit(Intent intent)
        {
            var seq = inner.Submit(intent);
            if (sent.Count >= MaxRemembered)
            {
                sent.Clear(); // replies that never came; the HUD loses at most one warning
            }

            sent[seq] = (intent, yieldAtRisk(intent));
            return seq;
        }
    }

    private sealed class NoToolInput : IToolInputSource
    {
        public ToolInputFrame Take() => default;
    }
}
