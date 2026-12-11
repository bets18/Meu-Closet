import { router } from 'expo-router';
import { Pressable, ScrollView, StyleSheet, Text } from 'react-native';

import { cor } from '@/lib/tema';

// O menu do "+" (estilo Picsart).
const OPCOES = [
  { titulo: 'Cadastrar peças', sub: 'Uma ou várias fotos de uma vez', rota: '/cadastrar' as const },
  { titulo: 'Pedir um look', sub: 'A IA monta 2 opções com as suas peças', rota: '/look/novo' as const },
  { titulo: 'Look com peças que eu escolher', sub: 'Em breve' },
  { titulo: 'Só ver montado', sub: 'Em breve' },
];

export default function Criar() {
  return (
    <ScrollView contentContainerStyle={{ padding: 16, gap: 12 }}>
      {OPCOES.map((o) => (
        <Pressable
          key={o.titulo}
          disabled={!o.rota}
          onPress={() => o.rota && router.push(o.rota)}
          style={({ pressed }) => [st.cartao, !o.rota && { opacity: 0.45 }, pressed && { opacity: 0.7 }]}>
          <Text style={st.titulo}>{o.titulo}</Text>
          <Text style={st.sub}>{o.sub}</Text>
        </Pressable>
      ))}
    </ScrollView>
  );
}

const st = StyleSheet.create({
  cartao: { padding: 18, borderRadius: 14, backgroundColor: cor.fundoSuave },
  titulo: { fontSize: 17, fontWeight: '600', color: cor.texto },
  sub: { fontSize: 13, color: cor.textoSuave, marginTop: 4 },
});
