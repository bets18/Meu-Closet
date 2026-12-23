import { Image } from 'expo-image';
import { useMemo, useRef } from 'react';
import { ActivityIndicator, Pressable, ScrollView, StyleSheet, Text, View, type ViewStyle } from 'react-native';

import { fonteFoto, type Peca } from '@/lib/api';
import { rotulo } from '@/lib/rotulos';
import { cor } from '@/lib/tema';

export function Botao({ titulo, onPress, tipo = 'cheio', carregando, desativado, estilo }: {
  titulo: string; onPress: () => void; tipo?: 'cheio' | 'contorno' | 'texto';
  carregando?: boolean; desativado?: boolean; estilo?: ViewStyle;
}) {
  const off = desativado || carregando;
  return (
    <Pressable
      onPress={onPress}
      disabled={off}
      role="button"
      aria-label={titulo}
      aria-disabled={off}
      aria-busy={carregando}
      style={({ pressed }) => [s.botao, s[tipo], (pressed || off) && { opacity: 0.6 }, estilo]}>
      {carregando ? (
        <ActivityIndicator color={tipo === 'cheio' ? '#fff' : cor.destaque} />
      ) : (
        <Text style={[s.botaoTexto, tipo !== 'cheio' && { color: cor.destaque }]}>{titulo}</Text>
      )}
    </Pressable>
  );
}

export function Chip({ texto, ativo, onPress }: { texto: string; ativo?: boolean; onPress?: () => void }) {
  return (
    <Pressable onPress={onPress} role="button" aria-label={texto} aria-selected={!!ativo}
      hitSlop={{ top: 4, bottom: 4 }} style={[s.chip, ativo && s.chipAtivo]}>
      <Text style={[s.chipTexto, ativo && { color: '#fff' }]}>{texto}</Text>
    </Pressable>
  );
}

/** Linha de chips para escolher um valor (ou vários, se `multiplo`). */
export function Escolha({ opcoes, valor, onChange, multiplo }: {
  opcoes: string[]; valor: string | string[] | null; onChange: (v: any) => void; multiplo?: boolean;
}) {
  const sel = Array.isArray(valor) ? valor : valor ? [valor] : [];
  // As escolhidas ao abrir a tela vêm primeiro (não precisa rolar para achá-las).
  // A ordem fica fixa depois disso, para os chips não pularem enquanto você toca.
  const iniciais = useRef(sel);
  const ordem = useMemo(
    () => [...opcoes.filter((o) => iniciais.current.includes(o)), ...opcoes.filter((o) => !iniciais.current.includes(o))],
    [opcoes],
  );
  return (
    <ScrollView horizontal showsHorizontalScrollIndicator={false} style={{ flexGrow: 0, flexShrink: 0 }} contentContainerStyle={{ gap: 6, paddingVertical: 4 }}>
      {ordem.map((o) => (
        <Chip
          key={o}
          texto={rotulo(o)}
          ativo={sel.includes(o)}
          onPress={() =>
            multiplo ? onChange(sel.includes(o) ? sel.filter((x) => x !== o) : [...sel, o]) : onChange(o)
          }
        />
      ))}
    </ScrollView>
  );
}

/** Foto da peça: a foto IA quando existe e `modoIA` está ligado; senão a original. */
export function FotoPeca({ peca, modoIA, estilo, semAviso }: { peca: Peca; modoIA: boolean; estilo?: any; semAviso?: boolean }) {
  const usarIA = modoIA && peca.foto_ia_status === 'pronta' && peca.foto_ia;
  return (
    <View style={[s.foto, estilo]}>
      <Image
        source={fonteFoto(usarIA ? peca.foto_ia : peca.foto_original)}
        style={StyleSheet.absoluteFill}
        contentFit={usarIA ? 'contain' : 'cover'}
        transition={150}
      />
      {modoIA && !usarIA && !semAviso && peca.status !== 'processando' && (
        <Text style={s.semIA}>{peca.foto_ia_status === 'erro' ? 'foto IA deu erro' : peca.foto_ia_no_lote ? 'foto IA chega em até 24 h' : 'foto IA na fila'}</Text>
      )}
    </View>
  );
}

export function Titulo({ children }: { children: string }) {
  return <Text style={s.titulo}>{children}</Text>;
}

export const s = StyleSheet.create({
  botao: { paddingVertical: 13, paddingHorizontal: 18, borderRadius: 12, alignItems: 'center', justifyContent: 'center' },
  cheio: { backgroundColor: cor.destaque },
  contorno: { borderWidth: 1.5, borderColor: cor.destaque },
  texto: {},
  botaoTexto: { color: '#fff', fontWeight: '600', fontSize: 15 },
  chip: { paddingVertical: 10, paddingHorizontal: 14, borderRadius: 999, backgroundColor: cor.fundoSuave },
  chipAtivo: { backgroundColor: cor.destaque },
  chipTexto: { fontSize: 14, color: cor.texto },
  foto: { backgroundColor: cor.fundoFoto, borderRadius: 12, overflow: 'hidden', aspectRatio: 3 / 4 },
  semIA: { position: 'absolute', bottom: 6, left: 6, right: 6, fontSize: 10, color: cor.textoSuave, textAlign: 'center',
    backgroundColor: 'rgba(255,255,255,0.85)', borderRadius: 6, paddingVertical: 2 },
  titulo: { fontSize: 24, fontWeight: '700', color: cor.texto },
});
