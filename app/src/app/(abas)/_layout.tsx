import { Redirect } from 'expo-router';
import { Tabs } from 'expo-router/js-tabs';
import { useEffect, useState } from 'react';
import { ActivityIndicator, Text, View, type ColorValue } from 'react-native';

import { credenciais } from '@/lib/api';
import { cor } from '@/lib/tema';

// Ícones provisórios em texto; o visual final fica para a etapa de design.
const icone = (simbolo: string) => ({ color }: { color: ColorValue }) => (
  <Text style={{ fontSize: 20, color }}>{simbolo}</Text>
);

export default function Abas() {
  // sem endereço ou senha salvos, vai para a tela de entrar
  const [logado, setLogado] = useState<boolean | null>(null);
  useEffect(() => {
    credenciais().then(({ url, senha }) => setLogado(!!url && !!senha));
  }, []);

  if (logado === null) {
    return (
      <View style={{ flex: 1, alignItems: 'center', justifyContent: 'center' }}>
        <ActivityIndicator color={cor.destaque} />
      </View>
    );
  }
  if (!logado) return <Redirect href="/entrar" />;

  return (
    <Tabs screenOptions={{ tabBarActiveTintColor: cor.destaque, headerTitleAlign: 'left' }}>
      <Tabs.Screen name="index" options={{ title: 'Início', tabBarIcon: icone('⌂') }} />
      <Tabs.Screen name="armario" options={{ title: 'Armário', tabBarIcon: icone('▦') }} />
      <Tabs.Screen name="criar" options={{ title: 'Criar', tabBarIcon: icone('＋') }} />
      <Tabs.Screen name="looks" options={{ title: 'Looks', tabBarIcon: icone('♡') }} />
      <Tabs.Screen name="shop" options={{ title: 'Shop', tabBarIcon: icone('◇') }} />
    </Tabs>
  );
}
