using System.Numerics;

using Horyzont.Core.World.Blocks;

namespace Horyzont.Core.World.Constructs;

/// <summary>
/// Shape of an open door (K6-30): a thin panel on the block-local −X wall of its cell. The mesh <c>builtin:door_open</c> and
/// <see cref="ConstructRaycast"/> share these numbers: the rest of the cell stops neither an aim ray nor a line of sight.
/// </summary>
public static class DoorPanel
{
    /// <summary>Thickness of the panel in metres.</summary>
    public const float Thickness = 0.1f;

    /// <summary>True for a block that is drawn as the open panel: a well-formed cube door whose function state is not 0.</summary>
    /// <param name="content">Block definitions of the world.</param>
    /// <param name="block">The block.</param>
    /// <returns>Whether the block is an open door.</returns>
    public static bool IsOpen(BlockContentTable content, BlockState block)
    {
        ArgumentNullException.ThrowIfNull(content);
        if (block.FunctionState == 0 || !block.IsWellFormed)
        {
            return false;
        }

        var definition = content.Get(block.TypeId);
        return definition.Shape == BlockShape.Cube && definition.Function.Kind == BlockFunctionKind.Door;
    }

    /// <summary>The box of the panel inside its unit cell, in construct axes.</summary>
    /// <param name="orientation">Orientation of the block.</param>
    /// <param name="min">Lowest corner, relative to the corner of the cell.</param>
    /// <param name="max">Highest corner.</param>
    public static void Bounds(byte orientation, out Vector3 min, out Vector3 max)
    {
        min = Vector3.Zero;
        max = Vector3.One;
        switch (BlockOrientation.ToConstruct(orientation, Face.NegX))
        {
            case Face.PosX:
                min.X = 1f - Thickness;
                break;
            case Face.NegX:
                max.X = Thickness;
                break;
            case Face.PosY:
                min.Y = 1f - Thickness;
                break;
            case Face.NegY:
                max.Y = Thickness;
                break;
            case Face.PosZ:
                min.Z = 1f - Thickness;
                break;
            default:
                max.Z = Thickness;
                break;
        }
    }
}
