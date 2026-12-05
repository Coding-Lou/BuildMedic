namespace BuildFarm.App;

public static class DamageCalculator
{
    // Armor reduces damage, but a hit always deals at least 1.
    public static int Calculate(int attack, int armor, bool critical = false)
    {
        ArgumentOutOfRangeException.ThrowIfNegative(attack);
        ArgumentOutOfRangeException.ThrowIfNegative(armor);

        int damage = Math.Max(1, attack - armor);
        return critical ? damage * 2 : damage;
    }
}
