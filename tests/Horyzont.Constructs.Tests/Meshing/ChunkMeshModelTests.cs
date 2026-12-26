using System.Numerics;
using System.Runtime.InteropServices;

using FsCheck.Xunit;

using Horyzont.Constructs.Meshing;
using Horyzont.Core.World.Constructs;

using static Horyzont.Constructs.Tests.Meshing.ModelMeshContent;

namespace Horyzont.Constructs.Tests.Meshing;

/// <summary>W2-M1: blocks with a <c>model</c> draw no faces and no shape, keep their collision byte for byte and are listed as model instances.</summary>
public sealed class ChunkMeshModelTests
{
    private static readonly BlockRenderTable _models = ModelMeshContent.Table(withModels: true);
    private static readonly BlockRenderTable _plain = ModelMeshContent.Table(withModels: false);

    private static ChunkMeshData Mesh(BlockRenderTable table, ChunkMeshInput input) => FunctionalMeshContent.Mesh(table, input);

    private static ChunkMeshInput Input(params (int X, int Y, int Z, uint Value)[] cells) => TestContent.Input(cells);

    private static Dictionary<(int X, int Y, int Z, Face Face), int> RenderFaces(ChunkMeshData data) => TestContent.RenderFaces(data);

    private static bool SameBytes(ReadOnlySpan<Vector3> a, ReadOnlySpan<Vector3> b) =>
        MemoryMarshal.AsBytes(a).SequenceEqual(MemoryMarshal.AsBytes(b));

    private static Dictionary<(int X, int Y, int Z), BlockModelPart> Parts(ChunkMeshData data) =>
        data.Models.ToArray().ToDictionary(m => ((int)m.X, (int)m.Y, (int)m.Z), m => m.Part);

    [Fact]
    public void CubeWithModel_DrawsNoFaces_OneInstance_CollisionLikeThePlainCube()
    {
        var input = Input((5, 5, 5, Pack(Chest, 3)));

        var data = Mesh(_models, input);
        var plain = Mesh(_plain, input);

        Assert.True(data.Cubes.IsEmpty);
        Assert.True(data.Shapes.IsEmpty);
        Assert.Equal(new BlockModelInstance(Chest, BlockModelPart.Single, 5, 5, 5, 3, 0), Assert.Single(data.Models.ToArray()));
        Assert.Equal(36, data.CollisionFaces.Length);
        Assert.True(SameBytes(plain.CollisionFaces, data.CollisionFaces));
        Assert.True(plain.Models.IsEmpty);
        Assert.Equal(6, RenderFaces(plain).Count);
    }

    [Fact]
    public void CubeWithModel_SolidNeighbourShowsTheFaceTowardsIt()
    {
        var input = Input((5, 5, 5, Pack(Chest)), (6, 5, 5, Pack(Stone)));

        var withModel = RenderFaces(Mesh(_models, input));
        var plain = RenderFaces(Mesh(_plain, input));

        Assert.Equal(6, withModel.Count);
        Assert.True(withModel.ContainsKey((6, 5, 5, Face.NegX)));
        Assert.Equal(10, plain.Count);
        Assert.False(plain.ContainsKey((6, 5, 5, Face.NegX)));
    }

    [Fact]
    public void ModelBetweenTwoCubes_BothFacesTowardsItAreDrawn()
    {
        var data = Mesh(_models, Input((4, 5, 5, Pack(Stone)), (5, 5, 5, Pack(Chest)), (6, 5, 5, Pack(Stone))));

        var faces = RenderFaces(data);

        Assert.True(faces.ContainsKey((4, 5, 5, Face.PosX)));
        Assert.True(faces.ContainsKey((6, 5, 5, Face.NegX)));
        Assert.Equal(12, faces.Count);
    }

    [Fact]
    public void BedLikeSlabWithModel_NoShape_MeshCollisionLikeThePlainSlab()
    {
        foreach (byte orientation in new byte[] { 0, 9, 13, 22 })
        {
            var input = Input((7, 2, 9, Pack(Bed, orientation)));

            var data = Mesh(_models, input);
            var plain = Mesh(_plain, input);

            Assert.True(data.Shapes.IsEmpty);
            Assert.True(data.Cubes.IsEmpty);
            Assert.False(plain.Shapes.IsEmpty);
            Assert.False(data.CollisionFaces.IsEmpty);
            Assert.True(SameBytes(plain.CollisionFaces, data.CollisionFaces));
            Assert.Equal(new BlockModelInstance(Bed, BlockModelPart.Single, 7, 2, 9, orientation, 0), Assert.Single(data.Models.ToArray()));
        }
    }

    [Fact]
    public void ClosedDoorWithModel_Collides_OpenDoorDoesNot()
    {
        var closed = Input((5, 5, 5, Pack(Door)));
        var open = Input((5, 5, 5, Pack(Door, 0, 1)));

        var closedData = Mesh(_models, closed);
        var openData = Mesh(_models, open);

        Assert.True(closedData.Cubes.IsEmpty);
        Assert.True(SameBytes(Mesh(_plain, closed).CollisionFaces, closedData.CollisionFaces));
        Assert.Equal(36, closedData.CollisionFaces.Length);
        Assert.Equal(new BlockModelInstance(Door, BlockModelPart.Single, 5, 5, 5, 0, 0), Assert.Single(closedData.Models.ToArray()));
        Assert.True(openData.Shapes.IsEmpty);
        Assert.True(openData.Cubes.IsEmpty);
        Assert.True(openData.CollisionFaces.IsEmpty);
        Assert.Equal(new BlockModelInstance(Door, BlockModelPart.Single, 5, 5, 5, 0, 1), Assert.Single(openData.Models.ToArray()));
    }

    [Theory]
    [InlineData(0)]
    [InlineData(1)]
    public void MeshDoorWithModel_CollisionMatchesTheSameStateWithoutModel(byte state)
    {
        var input = Input((5, 5, 5, Pack(MeshDoor, state: state)));
        using var data = Mesh(_models, input);
        using var plain = Mesh(_plain, input);

        Assert.True(SameBytes(plain.CollisionFaces, data.CollisionFaces));
        Assert.True(data.Shapes.IsEmpty);
        Assert.Single(data.Models.ToArray());
    }

    [Theory]
    [InlineData(1, 0)]
    [InlineData(2, 0)]
    [InlineData(3, 0)]
    [InlineData(1, 1)]
    [InlineData(2, 1)]
    [InlineData(3, 1)]
    public void DoorColumn_PartsFollowTheNeighboursInTheirLocalUp(int height, byte state)
    {
        var cells = Enumerable.Range(0, height).Select(i => (5, 5 + i, 5, Pack(Door, state: state))).ToArray();

        var parts = Parts(Mesh(_models, Input(cells)));

        BlockModelPart[] expected = height switch
        {
            1 => [BlockModelPart.Single],
            2 => [BlockModelPart.Bottom, BlockModelPart.Top],
            _ => [BlockModelPart.Bottom, BlockModelPart.Middle, BlockModelPart.Top],
        };
        Assert.Equal(height, parts.Count);
        for (var i = 0; i < height; i++)
        {
            Assert.Equal(expected[i], parts[(5, 5 + i, 5)]);
        }
    }

    [Fact]
    public void DoorColumn_AcrossAChunkBorder_IsConnectedFromBothSides()
    {
        // Lower chunk: its top cell has a door of the chunk above in the border row.
        var lower = Mesh(_models, Input((3, 15, 3, Pack(Door)), (3, 16, 3, Pack(Door))));

        // Upper chunk: its bottom cell has a door of the chunk below in the border row.
        var upper = Mesh(_models, Input((3, 0, 3, Pack(Door)), (3, -1, 3, Pack(Door))));

        Assert.Equal(BlockModelPart.Bottom, Assert.Single(lower.Models.ToArray()).Part);
        Assert.Equal(BlockModelPart.Top, Assert.Single(upper.Models.ToArray()).Part);
    }

    [Fact]
    public void DoorColumn_AlongTheBorderOfAnotherAxis_IsConnectedToo()
    {
        var east = Mesh(_models, Input((15, 4, 4, Pack(Door, 8)), (16, 4, 4, Pack(Door, 8))));
        var west = Mesh(_models, Input((0, 4, 4, Pack(Door, 8)), (-1, 4, 4, Pack(Door, 8))));

        Assert.Equal(BlockModelPart.Bottom, Assert.Single(east.Models.ToArray()).Part); // orientation 8: up is +X
        Assert.Equal(BlockModelPart.Top, Assert.Single(west.Models.ToArray()).Part);
    }

    [Fact]
    public void DoorNextToADoorOfAnotherOrientationOrState_DoesNotConnect()
    {
        var turned = Parts(Mesh(_models, Input((5, 5, 5, Pack(Door)), (5, 6, 5, Pack(Door, 1)))));
        var open = Parts(Mesh(_models, Input((5, 5, 5, Pack(Door)), (5, 6, 5, Pack(Door, 0, 1)))));

        Assert.All(turned.Values, part => Assert.Equal(BlockModelPart.Single, part));
        Assert.All(open.Values, part => Assert.Equal(BlockModelPart.Single, part));
        Assert.Equal(2, turned.Count);
        Assert.Equal(2, open.Count);
    }

    [Fact]
    public void DoorNextToAnotherType_DoesNotConnect()
    {
        using var data = Mesh(_models, Input((5, 5, 5, Pack(Door)), (5, 6, 5, Pack(Chest))));

        Assert.All(data.Models.ToArray(), model => Assert.Equal(BlockModelPart.Single, model.Part));
        Assert.Equal(2, data.Models.Length);
    }

    [Fact]
    public void DoorColumn_UpsideDown_UsesTheLocalUp()
    {
        // Orientation 4: block-local up is -Y, so the lower door is the top of the column.
        var parts = Parts(Mesh(_models, Input((5, 5, 5, Pack(Door, 4)), (5, 6, 5, Pack(Door, 4)))));

        Assert.Equal(BlockModelPart.Top, parts[(5, 5, 5)]);
        Assert.Equal(BlockModelPart.Bottom, parts[(5, 6, 5)]);
    }

    [Fact]
    public void DoorColumn_Sideways_UsesTheLocalUp()
    {
        // Orientation 8: block-local up is +X; orientation 12: up is -X; orientation 16: up is +Z.
        var plusX = Parts(Mesh(_models, Input((5, 5, 5, Pack(Door, 8)), (6, 5, 5, Pack(Door, 8)))));
        var minusX = Parts(Mesh(_models, Input((5, 5, 5, Pack(Door, 12)), (6, 5, 5, Pack(Door, 12)))));
        var plusZ = Parts(Mesh(_models, Input((5, 5, 5, Pack(Door, 16)), (5, 5, 6, Pack(Door, 16)))));

        Assert.Equal(BlockModelPart.Bottom, plusX[(5, 5, 5)]);
        Assert.Equal(BlockModelPart.Top, plusX[(6, 5, 5)]);
        Assert.Equal(BlockModelPart.Top, minusX[(5, 5, 5)]);
        Assert.Equal(BlockModelPart.Bottom, minusX[(6, 5, 5)]);
        Assert.Equal(BlockModelPart.Bottom, plusZ[(5, 5, 5)]);
        Assert.Equal(BlockModelPart.Top, plusZ[(5, 5, 6)]);
    }

    [Fact]
    public void LitLampWithModel_StaysInLightCells_AndItsInstanceCarriesState1()
    {
        var lit = Mesh(_models, Input((2, 3, 4, Pack(Lamp, 0, 1))));
        var off = Mesh(_models, Input((2, 3, 4, Pack(Lamp))));

        Assert.Equal(new CellPos(2, 3, 4), Assert.Single(lit.LightCells.ToArray()));
        Assert.Equal(new BlockModelInstance(Lamp, BlockModelPart.Single, 2, 3, 4, 0, 1), Assert.Single(lit.Models.ToArray()));
        Assert.True(lit.Cubes.IsEmpty);
        Assert.True(off.LightCells.IsEmpty);
        Assert.Equal(0, Assert.Single(off.Models.ToArray()).FunctionState);
    }

    [Fact]
    public void ClearEmptiesTheModels_AndModelsAloneMakeTheDataNotEmpty()
    {
        // A cube without collision with a model: no face, no collision, only the instance.
        var data = Mesh(_models, Input((5, 5, 5, Pack(Ghost))));

        Assert.True(data.Cubes.IsEmpty);
        Assert.True(data.CollisionFaces.IsEmpty);
        Assert.Single(data.Models.ToArray());
        Assert.False(data.IsEmpty);

        data.Clear();

        Assert.True(data.Models.IsEmpty);
        Assert.True(data.IsEmpty);
    }

    [Fact]
    public void Instances_AreListedInCellOrder_WithBlocksOfEveryKind()
    {
        var data = Mesh(_models, Input((1, 0, 0, Pack(Bed)), (0, 7, 7, Pack(Stone)), (0, 0, 9, Pack(Slope, 5)), (0, 0, 2, Pack(Chest))));

        Assert.Equal(
            [Chest, Slope, Bed],
            data.Models.ToArray().Select(m => m.TypeId));
    }

    [Property(MaxTest = 60)]
    public void RandomChunks_CollisionIsIdenticalWithAndWithoutModels(ulong seed, byte density)
    {
        var input = RandomInput(seed, density % 101);

        var withModels = Mesh(_models, input);
        var plain = Mesh(_plain, input);

        Assert.True(SameBytes(plain.CollisionFaces, withModels.CollisionFaces));
        Assert.True(plain.Models.IsEmpty);
        Assert.Equal(CountModelCells(input), withModels.Models.Length);
        Assert.Equal(0, withModels.Shapes.VertexCount);

        // The only faces left are those of the cubes without a model.
        Assert.All(RenderFaces(withModels).Keys, face => Assert.Equal(Stone, TypeAt(input, face.X, face.Y, face.Z)));
    }

    private static int CountModelCells(ChunkMeshInput input)
    {
        var count = 0;
        for (var x = 0; x < 16; x++)
        {
            for (var y = 0; y < 16; y++)
            {
                for (var z = 0; z < 16; z++)
                {
                    if (TypeAt(input, x, y, z) != 0 && TypeAt(input, x, y, z) != Stone)
                    {
                        count++;
                    }
                }
            }
        }

        return count;
    }

    private static int TypeAt(ChunkMeshInput input, int x, int y, int z) => new BlockState(input.Cells[ChunkMeshInput.Index(x, y, z)]).TypeId;
}
