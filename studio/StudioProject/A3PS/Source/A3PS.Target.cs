using UnrealBuildTool;
public class A3PSTarget : TargetRules {
 public A3PSTarget(TargetInfo Target) : base(Target) {
  Type = TargetType.Game;
  DefaultBuildSettings = BuildSettingsVersion.Latest;
  IncludeOrderVersion = EngineIncludeOrderVersion.Latest;
  ExtraModuleNames.Add("A3PS");
 }
}
