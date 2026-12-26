using FsCheck;
using FsCheck.Fluent;

using Horyzont.Core.Hashing;
using Horyzont.Core.Intents;
using Horyzont.Core.Items;
using Horyzont.Core.Operations;
using Horyzont.Core.Props;
using Horyzont.Core.Tests.Props;
using Horyzont.Core.Tests.Serialization;
using Horyzont.Testing;

namespace Horyzont.Core.Tests.Simulation;

/// <summary>
/// A harvest of a prop creates the whole yield or nothing (owner, 2026-12-26): whatever the player carries, the last hit either adds every item
/// of the yield, or is refused with <see cref="RejectReason.InventoryFull"/> and leaves the world as it was.
/// </summary>
public sealed class PropHarvestRoomProperties
{
    private const int Cases = 200;
    private const int TicksPerHit = 15;

    /// <summary>A slot that no tool blocks: hotbar slot 2..9 or bag slot 0..39, and what it holds (nothing, stone, gems or wood).</summary>
    private static Gen<(int Index, int Kind, int Missing)> OpenSlot { get; } =
        from index in Gen.Choose(0, 47)
        from kind in Gen.Choose(0, 3)
        from missing in Gen.Choose(0, 6)
        select (index, kind, missing);

    // The boulder gives two items (stone and gem), the pine one (wood); hotbar slot 1 holds 3..5 of at most 5 gems.
    private static Gen<(bool Boulder, int Gems, (int Index, int Kind, int Missing)[] Open)> Case { get; } =
        from boulder in Gen.Elements(true, false)
        from gems in Gen.Choose(3, 5)
        from length in Gen.Choose(0, 3)
        from open in OpenSlot.ArrayOf(length)
        select (boulder, gems, open.DistinctBy(s => s.Index).ToArray());

    [Fact]
    public void LastHit_CreatesTheWholeYieldOrNothing()
    {
        var harvested = 0;
        var refused = 0;
        Kit.ForAll(
            Case,
            c =>
            {
                var f = new PropWorldFixture();
                var prop = f.FindProp(c.Boulder ? PropKindV1.Boulder : PropKindV1.Pine);
                f.StandBeside(prop, 3f);
                Load(f, c.Gems, c.Open);
                Assert.True(f.Content.TryGetProp(prop.Kind, out var def));
                var fits = Fits(f, def.Yield.Select(y => (y.ItemKey, (int)y.Count)));
                var before = def.Yield.Select(y => f.Count(y.ItemKey)).ToArray();

                // Wear until the last hit: it is the first one that is refused or carries an operation.
                var hit = new PropHitIntent(PropWorldFixture.Planet, prop.Id, 0);
                IntentResult result;
                ulong hash;
                do
                {
                    f.Sim.Ticks(TicksPerHit);
                    hash = StateHasher.Hash(f.State);
                    result = f.Submit(hit);
                }
                while (result.IsAccepted && result.Applied is null);

                var gained = def.Yield.Select((y, i) => f.Count(y.ItemKey) - before[i]).ToArray();
                if (fits)
                {
                    harvested++;
                    Assert.True(result.IsAccepted, $"{result.Reason}");
                    Assert.Equal(def.Yield.Select(y => (int)y.Count), gained);
                }
                else
                {
                    refused++;
                    Assert.Equal(RejectReason.InventoryFull, result.Reason);
                    Assert.Equal(hash, StateHasher.Hash(f.State));
                    Assert.All(gained, g => Assert.Equal(0, g));
                }
            },
            Cases);

        Assert.True(harvested >= Cases / 10 && refused >= Cases / 10, $"harvested {harvested}, refused {refused}");
    }

    private static int MaxStack(PropWorldFixture f, string key) =>
        f.Content.Items.TryGet(key, out var item) ? item.MaxStack : throw new ArgumentException($"No item '{key}' in the content.", nameof(key));

    /// <summary>Puts a single tool into every slot but the open ones, which get what the case says.</summary>
    private static void Load(PropWorldFixture f, int gems, (int Index, int Kind, int Missing)[] open)
    {
        if (gems > 3)
        {
            f.GiveHotbar(1, 1, SurvivalContentFactory.GemKey, gems - 3, 5);
        }

        var ops = new List<Operation>();
        for (var index = 0; index < 48; index++)
        {
            var slot = index < 8
                ? new SlotRef(PropWorldFixture.Hotbar(), (ushort)(index + 2))
                : new SlotRef(PropWorldFixture.Bag(), (ushort)(index - 8));
            var key = SurvivalContentFactory.ToolKey;
            var count = 1;
            var at = Array.FindIndex(open, s => s.Index == index);
            if (at >= 0)
            {
                if (open[at].Kind == 0)
                {
                    continue;
                }

                key = open[at].Kind switch
                {
                    1 => SurvivalContentFactory.StoneKey,
                    2 => SurvivalContentFactory.GemKey,
                    _ => SurvivalContentFactory.WoodKey,
                };
                count = Math.Max(1, MaxStack(f, key) - open[at].Missing);
            }

            ops.Add(new ItemCreateOp(slot, f.Item(key), (ushort)count, (ushort)MaxStack(f, key), ItemSource.Admin));
        }

        f.Apply(new CompoundOp(ops.ToArray()));
    }

    /// <summary>The model: partial stacks first; what is left of an item needs empty slots, and the items of one yield share them.</summary>
    private static bool Fits(PropWorldFixture f, IEnumerable<(string Key, int Count)> yield)
    {
        var slots = new[] { PropWorldFixture.Hotbar(), PropWorldFixture.Bag() }
            .SelectMany(id => f.State.Containers.TryGet(id, out var container) ? container.Slots.ToArray() : [])
            .ToArray();
        var empty = slots.Count(s => s.IsEmpty);
        foreach (var (key, count) in yield)
        {
            var type = f.Item(key);
            var max = MaxStack(f, key);
            var left = count - slots.Where(s => !s.IsEmpty && s.Type == type).Sum(s => max - s.Count);
            if (left <= 0)
            {
                continue;
            }

            var needed = (left + max - 1) / max;
            if (needed > empty)
            {
                return false;
            }

            empty -= needed;
        }

        return true;
    }
}
