using Godot;

using Horyzont.Constructs.Content;
using Horyzont.Core.Protocol;

namespace Horyzont.Game.Constructs;

/// <summary>
/// One <see cref="Texture2DArray"/> (a layer per block material: <c>Id - 1</c>) and one <see cref="ShaderMaterial"/> for the whole
/// construct world. In K2 a material is a colour; textures come with K8-50.
/// </summary>
public sealed class BlockVisuals : IDisposable
{
    /// <summary>Resource path of the block shader.</summary>
    public const string ShaderPath = "res://shaders/blocks.gdshader";

    private const int TextureSize = 16;

    private BlockVisuals(Texture2DArray textures, ShaderMaterial material, BlockModelLibrary models)
    {
        Textures = textures;
        Material = material;
        Models = models;
    }

    /// <summary>Texture array of the block materials.</summary>
    public Texture2DArray Textures { get; }

    /// <summary>Material shared by every chunk surface.</summary>
    public ShaderMaterial Material { get; }

    /// <summary>Meshes of the block models (W2-M1); empty while no block names a model.</summary>
    public BlockModelLibrary Models { get; }

    /// <summary>Builds the textures, the material and the block models from the content.</summary>
    /// <param name="catalog">Block content.</param>
    /// <returns>The visuals.</returns>
    /// <exception cref="InvalidDataException">A model file or one of its parts is missing.</exception>
    public static BlockVisuals Create(BlockTypeCatalog catalog)
    {
        ArgumentNullException.ThrowIfNull(catalog);
        return Create(catalog, BlockModelLibrary.Load(catalog));
    }

    /// <summary>Builds the textures and the material from the content, with a ready model library (engine tests); the visuals own it.</summary>
    /// <param name="catalog">Block content.</param>
    /// <param name="models">The model library.</param>
    /// <returns>The visuals.</returns>
    internal static BlockVisuals Create(BlockTypeCatalog catalog, BlockModelLibrary models)
    {
        ArgumentNullException.ThrowIfNull(catalog);
        ArgumentNullException.ThrowIfNull(models);
        var images = new Godot.Collections.Array<Image>();
        foreach (var material in catalog.Materials)
        {
            images.Add(CreateLayer(material));
        }

        var textures = new Texture2DArray();
        var error = textures.CreateFromImages(images);
        if (error != Error.Ok)
        {
            throw new InvalidOperationException($"Cannot create the block texture array: {error}.");
        }

        var shader = ResourceLoader.Load<Shader>(ShaderPath) ?? throw new InvalidDataException($"Shader '{ShaderPath}' is missing.");
        var shaderMaterial = new ShaderMaterial { Shader = shader };
        shaderMaterial.SetShaderParameter("blocks", textures);

        // shortcut: one glow colour per material; two kinds of lamps with different colours need a material each.
        var glow = new Color[ProtocolConstants.MaxMaterials];
        foreach (var block in catalog.Blocks)
        {
            if (block.Light is { } light)
            {
                glow[block.Def.MaterialId - 1] = FromRgba8(light.Color);
            }
        }

        shaderMaterial.SetShaderParameter("glow_colors", glow);
        return new BlockVisuals(textures, shaderMaterial, models);
    }

    /// <inheritdoc />
    public void Dispose()
    {
        Models.Dispose();
        Material.Dispose();
        Textures.Dispose();
    }

    internal static Color FromRgba8(uint rgba) =>
        new(((rgba >> 24) & 0xFF) / 255f, ((rgba >> 16) & 0xFF) / 255f, ((rgba >> 8) & 0xFF) / 255f, (rgba & 0xFF) / 255f);

    private static Image CreateLayer(BlockMaterialDef material)
    {
        var image = Image.CreateEmpty(TextureSize, TextureSize, false, Image.Format.Rgba8);
        if (material.Id == BlockTypeCatalog.MissingMaterialId)
        {
            // Magenta-black checkerboard: an unmistakable "missing block".
            for (var y = 0; y < TextureSize; y++)
            {
                for (var x = 0; x < TextureSize; x++)
                {
                    image.SetPixel(x, y, ((x / 4) + (y / 4)) % 2 == 0 ? new Color(1, 0, 1) : new Color(0, 0, 0));
                }
            }

            return image;
        }

        var color = FromRgba8(material.ColorRgba8);
        var edge = new Color(color.R * 0.8f, color.G * 0.8f, color.B * 0.8f, color.A);
        for (var y = 0; y < TextureSize; y++)
        {
            for (var x = 0; x < TextureSize; x++)
            {
                var onEdge = x == 0 || y == 0;
                image.SetPixel(x, y, onEdge ? edge : color);
            }
        }

        return image;
    }
}
