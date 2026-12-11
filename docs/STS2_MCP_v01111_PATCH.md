# STS2_MCP v0.111.1+ Multiplayer Co-op Patch

This document describes the community multiplayer patch built on top of [`Gennadiyev/STS2MCP`](https://github.com/Gennadiyev/STS2MCP) (`55e0648`, MIT License) for **Slay the Spire 2 v0.111.1+**.

Prebuilt Release binary (`STS2_MCP.dll`, .NET 9 Release build, 0 Warnings / 0 Errors) and the standalone `.patch` file are attached to the [GitHub Releases](https://github.com/coolcoolwcr/sts2_companion_api/releases) page so any STS2 v0.111.1+ player can drop it directly into their game's `mods/` directory.

- **Prebuilt Asset**: `STS2_MCP.dll` (`238,080 bytes`)
- **SHA256**: `20c0e2f475b3d78dc78180a05cb7236655562095ea43e1bf8d8f4935d2644c15`

---

## Summary of Fixes (3 Changes)

### 1. Fix Multiplayer Host Black Screen When Discarding a Potion (`McpMod.Actions.cs`)
- **Root Cause**: `ExecuteDiscardPotion` previously called `_ = PotionCmd.Discard(potion);` directly, bypassing the multiplayer action sync queue. When a non-host player discarded a potion, state desynchronized and caused the 1P host to hit a permanent black screen on the next room transition.
- **Fix**: Enqueue a synchronized `DiscardPotionGameAction` via `RunManager.Instance.ActionQueueSynchronizer`:
  ```csharp
  RunManager.Instance.ActionQueueSynchronizer.RequestEnqueue(
      new DiscardPotionGameAction(player, (uint)slot, CombatManager.Instance.IsInProgress)
  );
  ```
- **Verification**: Verified in live 2P co-op through Act 3 F39 (Potion Courier / continuous discard & pickup) with zero host black screens and zero desyncs.

### 2. Support `AnyAlly` / `AnyPlayer` Co-op Targeting for Buff Cards & Potions (`McpMod.Actions.cs`)
- Added `ResolveAllyTarget(localPlayer, targetId, preferTeammate)` for `ExecutePlayCard` and `ExecuteUsePotion`.
- Accepts `"self"` / `"me"`, `"ally"` / `"teammate"`, `NetId`, `CombatId`, or character name/ID. Defaults to teammate for `TargetType.AnyAlly` and self for `TargetType.AnyPlayer`.

### 3. Adapt to Slay the Spire 2 v0.111.1+ Lobby API Changes (`McpMod.StateBuilder.cs`)
- Read `_maxPlayers` safely via reflection helper (`GetInstanceFieldValue`).
- Migrated `LoadRunLobby` from removed `ConnectedPlayerIds` to the v0.111.1+ API (`lobby.PlayerCount`, `lobby.PlayerIds`, and `lobby.IsAboutToBeginGame()`).

---

## Installation (Drop-in DLL)

1. Download `STS2_MCP.dll` from the latest [GitHub Release](https://github.com/coolcoolwcr/sts2_companion_api/releases).
2. Verify SHA256 matches `20c0e2f475b3d78dc78180a05cb7236655562095ea43e1bf8d8f4935d2644c15`.
3. Replace `STS2_MCP.dll` inside your Slay the Spire 2 `mods/` folder (alongside the standard `mod_manifest.json` from `Gennadiyev/STS2MCP`).

---

## Full Unified Diff (Against `Gennadiyev/STS2MCP` @ `55e0648`)

```diff
diff --git a/McpMod.Actions.cs b/McpMod.Actions.cs
index 2553f3f..d1afe27 100644
--- a/McpMod.Actions.cs
+++ b/McpMod.Actions.cs
@@ -123,7 +123,7 @@ public static partial class McpMod
         if (!card.CanPlay(out var reason, out _))
             return Error($"Card '{card.Title}' cannot be played: {reason}");
 
-        // Resolve target
+        // Resolve target (supports AnyEnemy, AnyAlly, and AnyPlayer for v0.111.1+ multiplayer buff cards)
         Creature? target = null;
         if (card.TargetType == TargetType.AnyEnemy)
         {
@@ -135,14 +135,26 @@ public static partial class McpMod
             if (target == null)
                 return Error($"Target '{targetId}' not found among alive enemies");
         }
+        else if (card.TargetType == TargetType.AnyAlly || card.TargetType == TargetType.AnyPlayer)
+        {
+            string? targetId = data.TryGetValue("target", out var targetElem) ? targetElem.GetString() : null;
+            target = ResolveAllyTarget(player, targetId, preferTeammate: card.TargetType == TargetType.AnyAlly);
+            if (target == null)
+                return Error($"Ally target '{targetId ?? "auto"}' not found among alive players");
+        }
 
         // Play the card via the action queue (same path as the game UI)
         RunManager.Instance.ActionQueueSynchronizer.RequestEnqueue(new PlayCardAction(card, target));
 
+        string targetLabel = target == null ? ""
+            : target.Monster != null ? $" targeting {SafeGetText(() => target.Monster.Title) ?? "enemy"}"
+            : target == player.Creature ? " targeting self"
+            : $" targeting ally {SafeGetText(() => target.Player?.Character?.Title) ?? target.Player?.NetId.ToString() ?? "ally"}";
+
         return new Dictionary<string, object?>
         {
             ["status"] = "ok",
-            ["message"] = $"Playing '{card.Title}'" + (target != null ? $" targeting {SafeGetText(() => target.Monster?.Title) ?? "target"}" : "")
+            ["message"] = $"Playing '{card.Title}'{targetLabel}"
         };
     }
 
@@ -219,9 +231,12 @@ public static partial class McpMod
                     return Error($"Target '{targetId}' not found among alive enemies");
                 break;
             case TargetType.Self:
+                target = player.Creature;
+                break;
             case TargetType.AnyAlly:
             case TargetType.AnyPlayer:
-                target = player.Creature;
+                string? allyId = data.TryGetValue("target", out var allyElem) ? allyElem.GetString() : null;
+                target = ResolveAllyTarget(player, allyId, preferTeammate: potion.TargetType == TargetType.AnyAlly) ?? player.Creature;
                 break;
             default:
                 target = null;
@@ -258,7 +273,7 @@ public static partial class McpMod
             return Error($"No potion in slot {slot}");
 
         string potionName = SafeGetText(() => potion.Title) ?? "unknown";
-        _ = PotionCmd.Discard(potion);
+        RunManager.Instance.ActionQueueSynchronizer.RequestEnqueue(new DiscardPotionGameAction(player, (uint)slot, CombatManager.Instance.IsInProgress));
 
         return new Dictionary<string, object?>
         {
@@ -1051,6 +1066,43 @@ public static partial class McpMod
             .FirstOrDefault(IsControlVisibleOrActionable);
     }
 
+    private static Creature? ResolveAllyTarget(Player localPlayer, string? targetId, bool preferTeammate)
+    {
+        var players = localPlayer.RunState?.Players;
+        if (players == null || players.Count == 0)
+            return localPlayer.Creature.IsAlive ? localPlayer.Creature : null;
+
+        if (!string.IsNullOrWhiteSpace(targetId))
+        {
+            string norm = targetId.Trim();
+            if (norm.Equals("self", System.StringComparison.OrdinalIgnoreCase) || norm.Equals("me", System.StringComparison.OrdinalIgnoreCase))
+                return localPlayer.Creature.IsAlive ? localPlayer.Creature : null;
+            if (norm.Equals("ally", System.StringComparison.OrdinalIgnoreCase) || norm.Equals("teammate", System.StringComparison.OrdinalIgnoreCase))
+                return players.FirstOrDefault(p => p != localPlayer && p.Creature.IsAlive)?.Creature
+                    ?? (localPlayer.Creature.IsAlive ? localPlayer.Creature : null);
+
+            foreach (var p in players)
+            {
+                if (!p.Creature.IsAlive) continue;
+                if (p.NetId.ToString() == norm
+                    || p.Creature.CombatId.ToString() == norm
+                    || (p.Character?.Id.Entry?.Equals(norm, System.StringComparison.OrdinalIgnoreCase) ?? false)
+                    || (SafeGetText(() => p.Character?.Title)?.Equals(norm, System.StringComparison.OrdinalIgnoreCase) ?? false))
+                {
+                    return p.Creature;
+                }
+            }
+            return null;
+        }
+
+        if (preferTeammate)
+        {
+            return players.FirstOrDefault(p => p != localPlayer && p.Creature.IsAlive)?.Creature
+                ?? (localPlayer.Creature.IsAlive ? localPlayer.Creature : null);
+        }
+        return localPlayer.Creature.IsAlive ? localPlayer.Creature : null;
+    }
+
     private static Creature? ResolveTarget(ICombatState combatState, string entityId)
     {
         // Try to match by entity_id pattern: "model_entry_N"
diff --git a/McpMod.StateBuilder.cs b/McpMod.StateBuilder.cs
index 76eee84..47ee9de 100644
--- a/McpMod.StateBuilder.cs
+++ b/McpMod.StateBuilder.cs
@@ -780,7 +780,7 @@ public static partial class McpMod
                 _ => lobby.NetService.Type.ToString().ToLowerInvariant()
             },
             ["game_mode"] = lobby.GameMode.ToString().ToLowerInvariant(),
-            ["max_players"] = lobby.MaxPlayers,
+            ["max_players"] = GetInstanceFieldValue(lobby, "_maxPlayers") as int? ?? 4,
             ["ascension"] = lobby.Ascension,
             ["max_ascension"] = lobby.MaxAscension,
             ["all_ready"] = lobby.Players.Count > 0 && lobby.Players.All(p => p.isReady),
@@ -970,20 +970,13 @@ public static partial class McpMod
             catch { }
 
             info["expected_player_count"] = lobby.Run?.Players?.Count ?? 0;
-            info["connected_player_count"] = lobby.ConnectedPlayerIds?.Count ?? 0;
+            info["connected_player_count"] = lobby.PlayerCount;
 
-            // LoadRunLobby no longer exposes IsAboutToBeginGame in the public game API,
-            // so derive the same readiness summary from connected players and ready flags.
-            // Without these fields, FormatLobbyMarkdown printed "All ready: false" unconditionally for load lobbies.
+            // v0.111+: LoadRunLobby exposes PlayerCount, PlayerIds, and IsAboutToBeginGame().
             bool aboutToBegin = false;
             try
             {
-                var runPlayers = lobby.Run?.Players;
-                var connectedPlayerIds = lobby.ConnectedPlayerIds;
-                aboutToBegin = runPlayers != null
-                    && connectedPlayerIds != null
-                    && runPlayers.Count > 0
-                    && runPlayers.All(player => connectedPlayerIds.Contains(player.NetId) && lobby.IsPlayerReady(player.NetId));
+                aboutToBegin = lobby.IsAboutToBeginGame();
             }
             catch { }
             info["all_ready"] = aboutToBegin;
@@ -993,11 +986,12 @@ public static partial class McpMod
             var players = new List<Dictionary<string, object?>>();
             try
             {
+                var connectedIds = lobby.PlayerIds != null ? new HashSet<ulong>(lobby.PlayerIds) : null;
                 if (lobby.Run?.Players != null)
                 {
                     foreach (var sp in lobby.Run.Players)
                     {
-                        bool isConnected = lobby.ConnectedPlayerIds?.Contains(sp.NetId) ?? false;
+                        bool isConnected = connectedIds?.Contains(sp.NetId) ?? false;
                         bool isReady = false;
                         try { isReady = lobby.IsPlayerReady(sp.NetId); } catch { }
                         players.Add(new Dictionary<string, object?>
```
