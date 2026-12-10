import { Stack } from 'expo-router';
import { StatusBar } from 'expo-status-bar';

import { cor } from '@/lib/tema';

export default function Raiz() {
  return (
    <>
      <StatusBar style="dark" />
      <Stack screenOptions={{ headerTintColor: cor.destaque, headerBackTitle: 'Voltar' }}>
        <Stack.Screen name="(abas)" options={{ headerShown: false }} />
        <Stack.Screen name="entrar" options={{ title: 'Entrar', headerBackVisible: false, gestureEnabled: false }} />
        <Stack.Screen name="cadastrar" options={{ title: 'Cadastrar peças' }} />
        <Stack.Screen name="lote/[id]" options={{ title: 'Conferir peças' }} />
        <Stack.Screen name="peca/[id]" options={{ title: 'Peça' }} />
      </Stack>
    </>
  );
}
