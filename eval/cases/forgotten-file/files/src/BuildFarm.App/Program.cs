using BuildFarm.App;

Console.WriteLine($"Normal hit:   {DamageCalculator.Calculate(attack: 50, armor: 20)}");
Console.WriteLine($"Critical hit: {DamageCalculator.Calculate(attack: 50, armor: 20, critical: true)}");
Console.WriteLine($"Blocked hit:  {DamageCalculator.Calculate(attack: 10, armor: 99)}");
Console.WriteLine(MatchReport.Summarize(hits: 3));
