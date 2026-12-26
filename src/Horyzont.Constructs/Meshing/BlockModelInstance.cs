namespace Horyzont.Constructs.Meshing;

/// <summary>One cell that the game draws with a 3D model instead of faces (W2-M1 D5).</summary>
/// <param name="TypeId">Block type id.</param>
/// <param name="Part">Variant of the model: always <see cref="BlockModelPart.Single"/> except for doors.</param>
/// <param name="X">Cell x inside the chunk, 0-15.</param>
/// <param name="Y">Cell y inside the chunk, 0-15.</param>
/// <param name="Z">Cell z inside the chunk, 0-15.</param>
/// <param name="Orientation">Orientation of the block, 0-23.</param>
/// <param name="FunctionState">Function state of the block, 0-7 (an open door, a lit lamp).</param>
public readonly record struct BlockModelInstance(ushort TypeId, BlockModelPart Part, byte X, byte Y, byte Z, byte Orientation, byte FunctionState);
