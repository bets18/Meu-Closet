import { Stack, router } from 'expo-router';
import { StatusBar } from 'expo-status-bar';
import { Fragment, useEffect, useState } from 'react';
import { ActivityIndicator, Platform, Pressable, Text, View } from 'react-native';
import { SafeAreaProvider } from 'react-native-safe-area-context';

import '@/lib/alerta-web';
import { credenciais } from '@/lib/api';
import { cutucarFila } from '@/lib/fila-nuvem';
import { cor } from '@/lib/tema';

export default function Raiz() {
  const [pronto, setPronto] = useState(false);

  useEffect(() => {
    credenciais().then(({ url, senha }) => {
      setPronto(true);
      if (!url || !senha) router.replace('/entrar');
      else cutucarFila(); // na nuvem: termina o que ficou na fila desde a última vez
    });
  }, []);

  if (!pronto) {
    return (
      <View style={{ flex: 1, alignItems: 'center', justifyContent: 'center' }}>
        <ActivityIndicator color={cor.destaque} />
      </View>
    );
  }
  // na web o expo-router informa bordas zeradas: este provider mede de verdade (barrinha de baixo do iPhone)
  const Bordas = Platform.OS === 'web' ? SafeAreaProvider : Fragment;
  return (
    <Bordas>
      <StatusBar style="dark" />
      <Stack
        screenOptions={{
          headerTintColor: cor.destaque,
          headerBackTitle: 'Voltar',
          // na web (app na Tela de Início do iPhone) não há botão de voltar do navegador nem gesto: põe um sempre
          ...(Platform.OS === 'web' ? { headerLeft: () => <VoltarWeb /> } : {}),
        }}>
        <Stack.Screen name="(abas)" options={{ headerShown: false }} />
        <Stack.Screen
          name="entrar"
          options={{
            title: 'Endereço e senha',
            headerBackVisible: false,
            gestureEnabled: false,
            // na web: voltar só se veio do link "Endereço e senha do app" do Início (no primeiro acesso não há para onde voltar)
            ...(Platform.OS === 'web' ? { headerLeft: () => (router.canGoBack() ? <VoltarWeb /> : null) } : {}),
          }}
        />
        <Stack.Screen name="cadastrar" options={{ title: 'Cadastrar peças' }} />
        <Stack.Screen name="lote/[id]" options={{ title: 'Conferir peças' }} />
        <Stack.Screen name="peca/[id]" options={{ title: 'Peça' }} />
        <Stack.Screen name="look/novo" options={{ title: 'Pedir look' }} />
        <Stack.Screen name="look/montar" options={{ title: 'Montar look' }} />
        <Stack.Screen name="look/[id]" options={{ title: 'Look' }} />
        <Stack.Screen name="regras" options={{ title: 'Suas regras' }} />
        <Stack.Screen name="manequim" options={{ title: 'Meu manequim' }} />
      </Stack>
    </Bordas>
  );
}

function VoltarWeb() {
  return (
    <Pressable
      hitSlop={10}
      onPress={() => (router.canGoBack() ? router.back() : router.replace('/'))}
      style={{ paddingRight: 16, paddingLeft: 4 }}>
      <Text style={{ color: cor.destaque, fontSize: 17 }}>‹ Voltar</Text>
    </Pressable>
  );
}
