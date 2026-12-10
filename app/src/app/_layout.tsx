import { Stack } from 'expo-router';
import { StatusBar } from 'expo-status-bar';

import { cor } from '@/lib/tema';

export default function Raiz() {
  return (
    <>
      <StatusBar style="dark" />
      <Stack
        screenOptions={{
          headerTintColor: cor.destaque,
          headerBackTitle: 'Voltar',
          // no iOS 26 o cabeçalho é transparente por padrão e o conteúdo ficava por baixo dele e da ilha
          headerTransparent: false,
          headerStyle: { backgroundColor: cor.fundo },
        }}>
        <Stack.Screen name="(abas)" options={{ headerShown: false }} />
        <Stack.Screen name="entrar" options={{ title: 'Entrar', headerBackVisible: false, gestureEnabled: false }} />
        <Stack.Screen name="cadastrar" options={{ title: 'Cadastrar peças' }} />
        <Stack.Screen name="lote/[id]" options={{ title: 'Conferir peças' }} />
        <Stack.Screen name="peca/[id]" options={{ title: 'Peça' }} />
      </Stack>
    </>
  );
}
