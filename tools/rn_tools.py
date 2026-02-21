"""
rn_tools.py — React Native / Expo specific scaffolding helpers.

These are higher-level tools the Executor can call to scaffold
boilerplate without generating it from scratch each time.
"""

from __future__ import annotations

from tools.file_tools import write_file


# ---------------------------------------------------------------------------
# Component scaffolding
# ---------------------------------------------------------------------------

def scaffold_component(name: str, directory: str = "components") -> str:
    """
    Scaffold a blank React Native functional component.

    Args:
        name:      PascalCase component name (e.g. "GameBoard").
        directory: Relative directory inside the RN project.

    Returns:
        Success or error message from write_file.
    """
    path = f"{directory}/{name}.tsx"
    content = f"""\
import React from 'react';
import {{ StyleSheet, View, Text }} from 'react-native';

interface {name}Props {{
  // TODO: define props
}}

export function {name}({{ }}: {name}Props) {{
  return (
    <View style={{styles.container}}>
      <Text>{name}</Text>
    </View>
  );
}}

const styles = StyleSheet.create({{
  container: {{
    flex: 1,
    alignItems: 'center',
    justifyContent: 'center',
  }},
}});
"""
    return write_file(path, content)


def scaffold_screen(name: str) -> str:
    """
    Scaffold a blank Expo Router screen.

    Args:
        name: PascalCase screen name (e.g. "GameScreen").

    Returns:
        Success or error message from write_file.
    """
    path = f"app/{name.lower().replace('screen', '')}.tsx"
    content = f"""\
import React from 'react';
import {{ StyleSheet, View, Text, SafeAreaView }} from 'react-native';
import {{ Stack }} from 'expo-router';

export default function {name}() {{
  return (
    <SafeAreaView style={{styles.container}}>
      <Stack.Screen options={{{{ title: '{name.replace("Screen", "")}' }}}} />
      <View style={{styles.content}}>
        <Text>{name}</Text>
      </View>
    </SafeAreaView>
  );
}}

const styles = StyleSheet.create({{
  container: {{
    flex: 1,
    backgroundColor: '#000',
  }},
  content: {{
    flex: 1,
    alignItems: 'center',
    justifyContent: 'center',
  }},
}});
"""
    return write_file(path, content)


def scaffold_game_loop(name: str) -> str:
    """
    Scaffold a basic game loop hook using requestAnimationFrame.

    Args:
        name: Hook name without 'use' prefix (e.g. "GameLoop" → useGameLoop).

    Returns:
        Success or error message from write_file.
    """
    hook_name = f"use{name}"
    path = f"hooks/{hook_name}.ts"
    content = f"""\
import {{ useRef, useEffect, useCallback }} from 'react';

interface {name}Options {{
  onTick: (deltaMs: number) => void;
  fps?: number;
}}

/**
 * {hook_name} — drives a game update loop at a target frame rate.
 * Calls onTick with the elapsed milliseconds since the last frame.
 */
export function {hook_name}({{ onTick, fps = 60 }}: {name}Options): void {{
  const rafRef  = useRef<number>(0);
  const lastRef = useRef<number>(0);
  const interval = 1000 / fps;

  const tick = useCallback((timestamp: number) => {{
    if (lastRef.current === 0) lastRef.current = timestamp;
    const delta = timestamp - lastRef.current;

    if (delta >= interval) {{
      lastRef.current = timestamp - (delta % interval);
      onTick(delta);
    }}

    rafRef.current = requestAnimationFrame(tick);
  }}, [onTick, interval]);

  useEffect(() => {{
    rafRef.current = requestAnimationFrame(tick);
    return () => {{
      if (rafRef.current) cancelAnimationFrame(rafRef.current);
    }};
  }}, [tick]);
}}
"""
    return write_file(path, content)


def add_navigation_route(screen_name: str, route_path: str) -> str:
    """
    Document a new Expo Router route (informational — returns instructions
    because Expo Router is file-system based).

    Args:
        screen_name: Display name of the screen.
        route_path:  The file path relative to app/ (e.g. "game/index.tsx").

    Returns:
        Guidance string.
    """
    return (
        f"To add route '{route_path}': create the file at app/{route_path}. "
        f"Expo Router will automatically register it. "
        f"Use <Link href='/{route_path.replace('.tsx', '')}' /> to navigate."
    )
