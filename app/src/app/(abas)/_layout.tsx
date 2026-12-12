import Ionicons from '@expo/vector-icons/Ionicons';
import { Tabs } from 'expo-router/js-tabs';
import type { ComponentProps } from 'react';
import type { ColorValue } from 'react-native';

import { cor } from '@/lib/tema';

type NomeIcone = ComponentProps<typeof Ionicons>['name'];

// Ícones de verdade (Ionicons, grátis, já vem com o Expo): contorno quando a aba está fechada, cheio quando aberta.
const icone = (nome: string) => ({ color, focused }: { color: ColorValue; focused: boolean }) => (
  <Ionicons name={(focused ? nome : `${nome}-outline`) as NomeIcone} size={24} color={color as string} />
);

export default function Abas() {
  return (
    <Tabs
      screenOptions={{
        tabBarActiveTintColor: cor.destaque,
        headerTitleAlign: 'left',
      }}>
      <Tabs.Screen name="index" options={{ title: 'Início', tabBarIcon: icone('home') }} />
      <Tabs.Screen name="armario" options={{ title: 'Armário', tabBarIcon: icone('shirt') }} />
      <Tabs.Screen name="criar" options={{ title: 'Criar', tabBarIcon: icone('add-circle') }} />
      <Tabs.Screen name="looks" options={{ title: 'Looks', tabBarIcon: icone('heart') }} />
      <Tabs.Screen name="shop" options={{ title: 'Shop', tabBarIcon: icone('bag-handle') }} />
    </Tabs>
  );
}
