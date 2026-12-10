import { router } from 'expo-router';
import { Tabs } from 'expo-router/js-tabs';
import { Pressable, Text, type ColorValue } from 'react-native';

import { cor } from '@/lib/tema';

// Ícones provisórios em texto; o visual final fica para a etapa de design.
const icone = (simbolo: string) => ({ color }: { color: ColorValue }) => (
  <Text style={{ fontSize: 20, color }}>{simbolo}</Text>
);

export default function Abas() {
  return (
    <Tabs
      screenOptions={{
        tabBarActiveTintColor: cor.destaque,
        headerTitleAlign: 'left',
        // trocar o endereço do servidor (ex.: mudou de Wi-Fi) ou a senha
        headerRight: () => (
          <Pressable hitSlop={10} onPress={() => router.push('/entrar')} style={{ paddingHorizontal: 16 }}>
            <Text style={{ color: cor.destaque, fontSize: 15 }}>Servidor</Text>
          </Pressable>
        ),
      }}>
      <Tabs.Screen name="index" options={{ title: 'Início', tabBarIcon: icone('⌂') }} />
      <Tabs.Screen name="armario" options={{ title: 'Armário', tabBarIcon: icone('▦') }} />
      <Tabs.Screen name="criar" options={{ title: 'Criar', tabBarIcon: icone('＋') }} />
      <Tabs.Screen name="looks" options={{ title: 'Looks', tabBarIcon: icone('♡') }} />
      <Tabs.Screen name="shop" options={{ title: 'Shop', tabBarIcon: icone('◇') }} />
    </Tabs>
  );
}
