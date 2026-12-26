using System.Numerics;

using Horyzont.Core.Ids;
using Horyzont.Core.World;
using Horyzont.Core.World.Blocks;
using Horyzont.Core.World.Constructs;
using Horyzont.Testing;

namespace Horyzont.Core.Tests.World.Constructs;

/// <summary>
/// An open door lets a ray through except at its panel (K6-30). The column stands at x = 2 of a construct at the origin; with
/// orientation 0 the panel is x in [2, 2.1].
/// </summary>
public sealed class ConstructRaycastDoorTests
{
    private static readonly FrameRef _frame = FrameRef.Of(WorldFactory.HomePlanet);
    private static readonly CellPos _low = new(2, 0, 0);
    private static readonly CellPos _high = new(2, 1, 0);

    private static readonly BlockContentTable _content = BlockContentTable.Create(
        [
            new(FunctionalBlocks.StoneType, WorldFactory.StoneBlockKey), new(FunctionalBlocks.LampType, FunctionalBlocks.LampKey),
            new(FunctionalBlocks.DoorType, FunctionalBlocks.DoorKey),
        ],
        FunctionalBlocks.DefinitionsFor());

    public static TheoryData<byte> Orientations
    {
        get
        {
            var data = new TheoryData<byte>();
            for (byte orientation = 0; orientation < BlockState.OrientationCount; orientation++)
            {
                data.Add(orientation);
            }

            return data;
        }
    }

    private static WorldState World(params (CellPos Cell, ushort Type, byte Orientation, byte State)[] blocks)
    {
        var state = WorldFactory.CreateDefault();
        var construct = state.Constructs.Create(new EntityId(1), _frame, Vector3.Zero, Quaternion.Identity);
        foreach (var (cell, type, orientation, function) in blocks)
        {
            construct.SetBlock(cell, BlockState.Create(type, orientation, 0, function));
        }

        return state;
    }

    private static (CellPos, ushort, byte, byte) Door(CellPos cell, byte state = 1) => (cell, FunctionalBlocks.DoorType, 0, state);

    private static (CellPos, ushort, byte, byte) Stone(CellPos cell) => (cell, FunctionalBlocks.StoneType, 0, 0);

    private static bool Cast(WorldState state, Vector3 origin, Vector3 target, out ConstructHit hit) =>
        ConstructRaycast.Raycast(state.Constructs, _content, _frame, origin, Vector3.Normalize(target - origin), 20f, out hit);

    private static Vector3 Normal(Face face) => face switch
    {
        Face.PosX => Vector3.UnitX,
        Face.NegX => -Vector3.UnitX,
        Face.PosY => Vector3.UnitY,
        Face.NegY => -Vector3.UnitY,
        Face.PosZ => Vector3.UnitZ,
        _ => -Vector3.UnitZ,
    };

    [Fact]
    public void Raycast_OpenDoorEmptyPart_HitsTheCellBehind()
    {
        var state = World(Door(_low), Stone(new CellPos(2, 0, 3)));

        Assert.True(Cast(state, new Vector3(2.5f, 0.5f, -3f), new Vector3(2.5f, 0.5f, 3f), out var hit));

        Assert.Equal(new CellPos(2, 0, 3), hit.Cell);
        Assert.Equal(Face.NegZ, hit.Face);
        Assert.Equal(6f, hit.Distance, 4);
    }

    [Theory]
    [InlineData(5f, Face.PosX, 2.9f)]
    [InlineData(0f, Face.NegX, 2f)]
    public void Raycast_OpenDoorPanel_HitsTheDoorAtThePanelSurface(float fromX, Face face, float distance)
    {
        var state = World(Door(_low), Stone(new CellPos(4, 0, 4)));

        Assert.True(Cast(state, new Vector3(fromX, 0.5f, 0.5f), new Vector3(2.05f, 0.5f, 0.5f), out var hit));

        Assert.Equal(_low, hit.Cell);
        Assert.Equal(face, hit.Face);
        Assert.Equal(distance, hit.Distance, 4);
    }

    [Fact]
    public void Raycast_PanelMetThroughAnotherSide_ReportsTheFaceTheRayEnteredThrough()
    {
        var state = World(Door(_low));

        Assert.True(Cast(state, new Vector3(2.6f, 0.5f, -1f), new Vector3(2.1f, 0.5f, 0.5f), out var hit));

        Assert.Equal(_low, hit.Cell);
        Assert.Equal(Face.NegZ, hit.Face);
        Assert.Equal(new Vector3(-0.5f, 0f, 1.5f).Length(), hit.Distance, 4);
    }

    [Theory]
    [InlineData(FunctionalBlocks.DoorType, (byte)0)]
    [InlineData(FunctionalBlocks.LampType, (byte)1)]
    public void Raycast_ClosedDoorOrOtherBlockWithAState_BlocksAsAWholeCell(ushort type, byte function)
    {
        var state = World((_low, type, 0, function), Stone(new CellPos(2, 0, 3)));

        Assert.True(Cast(state, new Vector3(2.5f, 0.5f, -3f), new Vector3(2.5f, 0.5f, 3f), out var hit));

        Assert.Equal(_low, hit.Cell);
        Assert.Equal(3f, hit.Distance, 4);
    }

    [Fact]
    public void Raycast_EyeInsideAnOpenDoor_SeesOtherCellsAndItsOwnPanel()
    {
        var state = World(Door(_low), Stone(new CellPos(2, 0, 3)));
        var eye = new Vector3(2.5f, 0.5f, 0.5f);

        Assert.True(Cast(state, eye, eye + Vector3.UnitZ, out var through));
        Assert.Equal(new CellPos(2, 0, 3), through.Cell);
        Assert.True(Cast(state, eye, eye - Vector3.UnitX, out var panel));
        Assert.Equal(_low, panel.Cell);
        Assert.Equal(Face.PosX, panel.Face);
        Assert.Equal(0.4f, panel.Distance, 4);

        // The open door has no collision, so the eye may even be inside the panel.
        Assert.True(Cast(state, new Vector3(2.05f, 0.5f, 0.5f), new Vector3(2.05f, 0.5f, 3f), out var inside));
        Assert.Equal(new CellPos(2, 0, 3), inside.Cell);
    }

    [Theory]
    [MemberData(nameof(Orientations))]
    public void Raycast_EveryOrientation_PanelStandsOnTheLocalNegXWall(byte orientation)
    {
        var state = World((new CellPos(0, 0, 0), FunctionalBlocks.DoorType, orientation, 1));
        var wall = BlockOrientation.ToConstruct(orientation, Face.NegX);
        var normal = Normal(wall);
        var along = Normal((Face)(((int)wall + 2) % 6));
        var center = new Vector3(0.5f);

        Assert.True(Cast(state, center + (normal * 3f), center, out var outer));
        Assert.Equal(wall, outer.Face);
        Assert.Equal(2.5f, outer.Distance, 4);

        Assert.True(Cast(state, center - (normal * 3f), center, out var inner));
        Assert.Equal((Face)((int)wall ^ 1), inner.Face);
        Assert.Equal(3.4f, inner.Distance, 4);

        Assert.False(Cast(state, center - (along * 3f), center, out _));
        Assert.True(Cast(state, center + (normal * 0.45f) - (along * 3f), center + (normal * 0.45f), out var side));
        Assert.Equal(2.5f, side.Distance, 4);
    }

    [Fact]
    public void Raycast_OpenDoorColumn_PassesBothCellsAndHitsTheUpperPanel()
    {
        var state = World(Door(_low), Door(_high), Stone(new CellPos(2, 1, 2)));

        Assert.True(Cast(state, new Vector3(2.5f, 0.5f, -1f), new Vector3(2.5f, 1.5f, 2.5f), out var behind));
        Assert.Equal(new CellPos(2, 1, 2), behind.Cell);
        Assert.Equal(Face.NegZ, behind.Face);

        Assert.True(Cast(state, new Vector3(4f, 0.5f, 0.5f), new Vector3(2.1f, 1.5f, 0.5f), out var panel));
        Assert.Equal(_high, panel.Cell);
        Assert.Equal(new Vector3(1.9f, 1f, 0f).Length(), panel.Distance, 4);
    }

    [Fact]
    public void Raycast_ThroughAnOpenDoor_DoesNotAllocate()
    {
        var state = World(Door(_low), Stone(new CellPos(2, 0, 3)));
        var hits = 0;
        void Query()
        {
            for (var i = 0; i < 1000; i++)
            {
                hits += Cast(state, new Vector3(2.5f, 0.5f, -3f), new Vector3(2.5f, 0.5f, 3f), out _) ? 1 : 0;
                hits += Cast(state, new Vector3(5f, 0.5f, 0.5f), new Vector3(2.05f, 0.5f, 0.5f), out _) ? 1 : 0;
            }
        }

        Query();

        Assert.Equal(0, AllocationProbe.MinAllocatedBytes(Query, rounds: 10));
        Assert.True(hits >= 4000);
    }
}
