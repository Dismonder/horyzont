using System.Numerics;

using Horyzont.Core.Intents;
using Horyzont.Core.Items;
using Horyzont.Core.Operations;
using Horyzont.Core.Tests.BlockEntities;
using Horyzont.Core.World.Constructs;
using Horyzont.Testing;

using static Horyzont.Core.Tests.BlockEntities.FunctionalBlockFixture;

namespace Horyzont.Core.Tests.Simulation;

/// <summary>
/// Server line of sight around open doors (K6-30): only the panel of an open door blocks. The door column has orientation 0, so its
/// panel stands on the -X wall; a chest stands behind the column and player 1 looks at it from the front (+Z).
/// </summary>
public sealed class DoorSightTests
{
    private static readonly CellPos _behindDoor = new(3, 1, -1);

    private static readonly Vector3 _inFront = new(3.5f, 4001f, 3f);

    /// <summary>The eye is inside the upper block of the door column.</summary>
    private static readonly Vector3 _inDoorway = new(3.5f, 4001f, 0.5f);

    private static FunctionalBlockFixture Fixture(Vector3 feet, byte door)
    {
        var f = FunctionalBlockFixture.ForIntents();
        f.SetUpChestAt(_behindDoor, Player1);
        f.Apply(new CompoundOp(
        [
            SetFunctionState(FunctionalBlocks.DoorLowCell, FunctionalBlocks.DoorType, door),
            SetFunctionState(FunctionalBlocks.DoorHighCell, FunctionalBlocks.DoorType, door),
        ]));
        f.Move(Player1, feet);
        return f;
    }

    private static BlockConfigIntent ConfigureChest() =>
        new(ConstructId, _behindDoor, new ContainerAccessConfig(ContainerAccess.Private));

    [Fact]
    public void BlockConfig_ChestBehindAnOpenDoor_IsAccepted()
    {
        var f = Fixture(_inFront, door: 1);

        f.Accept(Player1, ConfigureChest());
    }

    [Fact]
    public void BlockConfig_ChestBehindAClosedDoor_IsNoLineOfSight()
    {
        var f = Fixture(_inFront, door: 0);

        f.AssertRejected(Player1, ConfigureChest(), RejectReason.NoLineOfSight);
    }

    [Fact]
    public void Toggle_OpenDoor_ClosesIt()
    {
        var f = Fixture(_inFront, door: 1);

        f.Accept(Player1, new BlockInteractIntent(ConstructId, FunctionalBlocks.DoorLowCell, BlockInteractAction.Toggle));

        Assert.Equal(0, f.BlockAt(FunctionalBlocks.DoorLowCell).FunctionState);
        Assert.Equal(0, f.BlockAt(FunctionalBlocks.DoorHighCell).FunctionState);
    }

    [Fact]
    public void BlockConfig_EyeInsideTheOpenDoor_ReachesTheChest()
    {
        var f = Fixture(_inDoorway, door: 1);

        f.Accept(Player1, ConfigureChest());
    }

    [Fact]
    public void Toggle_LampBeyondThePanel_IsNoLineOfSight()
    {
        var f = Fixture(_inDoorway, door: 1);

        f.AssertRejected(
            Player1, new BlockInteractIntent(ConstructId, FunctionalBlocks.LampCell, BlockInteractAction.Toggle), RejectReason.NoLineOfSight);
    }

    [Fact]
    public void PlaceBlock_IntoAnOpenDoorCell_IsCellOccupied()
    {
        var f = Fixture(_inFront, door: 1);

        f.AssertRejected(
            Player1,
            new PlaceBlockIntent(new ConstructFaceTarget(ConstructId, _behindDoor, Face.PosZ), FunctionalBlocks.StoneType, 0),
            RejectReason.CellOccupied);
    }
}
