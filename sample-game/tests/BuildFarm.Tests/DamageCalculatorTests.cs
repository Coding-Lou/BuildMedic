using BuildFarm.App;
using Xunit;

namespace BuildFarm.Tests;

public class DamageCalculatorTests
{
    [Theory]
    [InlineData(50, 20, false, 30)]
    [InlineData(50, 20, true, 60)]
    [InlineData(10, 99, false, 1)]
    public void Calculate_ReturnsExpectedDamage(int attack, int armor, bool critical, int expected)
    {
        Assert.Equal(expected, DamageCalculator.Calculate(attack, armor, critical));
    }

    [Fact]
    public void Calculate_RejectsNegativeAttack()
    {
        Assert.Throws<ArgumentOutOfRangeException>(() => DamageCalculator.Calculate(-1, 0));
    }
}
