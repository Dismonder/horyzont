using System.Diagnostics.CodeAnalysis;

namespace Horyzont.Constructs.Meshing;

/// <summary>Which part of a model a cell shows; only doors have more than <see cref="Single"/> (W2-M1 D3).</summary>
public enum BlockModelPart : byte
{
    /// <summary>The block is alone: every block but a door that is part of a column.</summary>
    [SuppressMessage("Naming", "CA1720:Identifier contains type name", Justification = "Single describes a standalone block model part.")]
    Single = 0,

    /// <summary>The lowest door of a column (a door of the same kind above it).</summary>
    Bottom = 1,

    /// <summary>A door with a door of the same kind above and below.</summary>
    Middle = 2,

    /// <summary>The highest door of a column (a door of the same kind below it).</summary>
    Top = 3,
}
