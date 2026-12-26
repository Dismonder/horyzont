using System.Diagnostics.CodeAnalysis;
using System.Text;

using Horyzont.Constructs.Content;
using Horyzont.Constructs.Meshing;
using Horyzont.Core.World.Blocks;
using Horyzont.Core.World.Constructs;

namespace Horyzont.Constructs.Tests.Meshing;

/// <summary>
/// Content for the block model tests of the mesher (W2-M1): the same blocks with and without a <c>model</c> field, so the output of
/// both tables can be compared cell by cell.
/// </summary>
internal static class ModelMeshContent
{
    public const ushort Stone = 1;
    public const ushort Chest = 2;
    public const ushort Bed = 3;
    public const ushort Door = 4;
    public const ushort Lamp = 5;
    public const ushort Slope = 6;
    public const ushort Ghost = 7;
    public const ushort MeshDoor = 8;

    private const int TypeCount = 8;

    /// <summary>A render table of the blocks above (types 1-8, core:missing is 9), with or without the model fields.</summary>
    public static BlockRenderTable Table(bool withModels)
    {
        var catalog = BlockTypeCatalog.Parse(Encoding.UTF8.GetBytes(Json(withModels)), new NoMeshes());
        return BlockRenderTable.Build(
            [
                .. catalog.BlockTypeKeys.Select((key, i) => new RegistryEntry((ushort)(i + 1), key)),
                new((ushort)(catalog.BlockTypeKeys.Count + 1), BlockTypeRegistry.MissingKey),
            ],
            catalog);
    }

    public static uint Pack(ushort type, byte orientation = 0, byte state = 0) => BlockState.Create(type, orientation, 0, state).Packed;

    /// <summary>A chunk with its border filled with random blocks of the types above, in random orientations and with function state 0 or 1.</summary>
    public static ChunkMeshInput RandomInput(ulong seed, int densityPercent)
    {
        var input = new ChunkMeshInput();
        input.Reset(TestContent.Key(), 1);
        var state = seed;
        for (var x = -1; x <= 16; x++)
        {
            for (var y = -1; y <= 16; y++)
            {
                for (var z = -1; z <= 16; z++)
                {
                    state += 0x9E3779B97F4A7C15UL;
                    var r = state;
                    r = (r ^ (r >> 30)) * 0xBF58476D1CE4E5B9UL;
                    r = (r ^ (r >> 27)) * 0x94D049BB133111EBUL;
                    r ^= r >> 31;
                    if ((int)(r % 100) >= densityPercent)
                    {
                        continue;
                    }

                    var type = (ushort)(1 + (int)((r >> 8) % TypeCount));
                    input.Cells[ChunkMeshInput.Index(x, y, z)] = Pack(type, (byte)((r >> 16) % 24), (byte)((r >> 40) % 2));
                }
            }
        }

        return input;
    }

    private static string Json(bool withModels)
    {
        string Model(string name) => withModels ? $", \"model\": \"{name}\"" : string.Empty;
        return $$"""
            {
              "formatVersion": 2,
              "materials": [ { "key": "stone", "color": "#808080" }, { "key": "wood", "color": "#A67B4B" }, { "key": "lamp", "color": "#F2E3B3" } ],
              "blocks": [
                { "key": "core:stone_block", "shape": "cube", "mass": 100, "material": "stone" },
                { "key": "core:chest", "shape": "cube", "mass": 100, "material": "wood", "function": { "kind": "chest", "slots": 4 }{{Model("chest")}} },
                { "key": "core:bed", "shape": "mesh", "mesh": "builtin:slab", "mass": 100, "material": "wood", "function": { "kind": "bed" }{{Model("bed")}} },
                { "key": "core:door", "shape": "cube", "mass": 100, "material": "wood", "function": { "kind": "door" }{{Model("door")}} },
                { "key": "core:lamp", "shape": "cube", "mass": 20, "material": "lamp",
                  "function": { "kind": "light", "range": 8, "color": "#FFD9A0", "energy": 1.5 }{{Model("lamp")}} },
                { "key": "core:slope", "shape": "mesh", "mesh": "builtin:slope", "mass": 100, "material": "stone"{{Model("slope")}} },
                { "key": "core:ghost", "shape": "cube", "mass": 100, "material": "wood", "collision": false{{Model("ghost")}} },
                { "key": "core:mesh_door", "shape": "mesh", "mesh": "builtin:slab", "mass": 100, "material": "wood",
                  "function": { "kind": "door" }{{Model("door")}} }
              ]
            }
            """;
    }

    private sealed class NoMeshes : IShapeMeshResolver
    {
        public bool TryResolve(string meshRef, [NotNullWhen(true)] out ShapeMesh? mesh)
        {
            mesh = null;
            return false;
        }
    }
}
