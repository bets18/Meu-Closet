import { useEffect, useMemo, useState } from 'react';
import { FlatList, Modal, Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';

import { Botao, Chip, FotoPeca } from '@/components/ui';
import { api, type Peca, type Vocabulario } from '@/lib/api';
import { rotulo } from '@/lib/rotulos';
import { cor } from '@/lib/tema';

const DO_LADO = ['bolsa', 'acessorio']; // ficam numa coluna menor ao lado do corpo

/**
 * As peças do look uma em cima da outra (cima, baixo, pés), sem gerar imagem.
 * Com `editando`, cada peça vira botão de trocar (abre o armário filtrado) e ganha um ✕.
 */
export function LookEmpilhado({ pecas, editando, aoTrocar, largura = 150 }: {
  pecas: Peca[];
  editando?: boolean;
  aoTrocar?: (ids: number[]) => void;
  largura?: number;
}) {
  const [escolhendo, setEscolhendo] = useState<{ papel?: string; trocar?: number } | null>(null);
  const corpo = pecas.filter((p) => !DO_LADO.includes(p.papel ?? ''));
  const lado = pecas.filter((p) => DO_LADO.includes(p.papel ?? ''));
  const ids = pecas.map((p) => p.id);

  function escolheu(nova: Peca) {
    // a nova peça entra no lugar da que foi tocada, ou da que tem o mesmo papel (fora acessórios)
    const sai = escolhendo?.trocar ?? (nova.papel !== 'acessorio' ? pecas.find((p) => p.papel === nova.papel)?.id : undefined);
    aoTrocar?.([...ids.filter((i) => i !== sai && i !== nova.id), nova.id]);
    setEscolhendo(null);
  }

  const item = (p: Peca, w: number, sobrepor: boolean) => (
    <Pressable
      key={p.id}
      disabled={!editando}
      onPress={() => setEscolhendo({ papel: p.papel ?? undefined, trocar: p.id })}
      style={[{ width: w }, sobrepor && { marginTop: -w * 0.18 }]}>
      <FotoPeca peca={p} modoIA semAviso estilo={{ width: w, backgroundColor: 'transparent' }} />
      {editando && (
        <>
          <Pressable hitSlop={8} style={st.tirar} onPress={() => aoTrocar?.(ids.filter((i) => i !== p.id))}>
            <Text style={st.tirarTexto}>✕</Text>
          </Pressable>
          <Text style={st.trocar}>trocar</Text>
        </>
      )}
    </Pressable>
  );

  return (
    <View>
      <View style={st.palco}>
        <View style={{ alignItems: 'center' }}>{corpo.map((p, n) => item(p, largura, n > 0))}</View>
        {lado.length > 0 && <View style={{ gap: 8 }}>{lado.map((p) => item(p, largura * 0.55, false))}</View>}
      </View>
      {editando && (
        <Botao titulo="+ Pôr outra peça" tipo="texto" onPress={() => setEscolhendo({})} />
      )}
      <EscolherPeca
        key={`${escolhendo?.papel}-${escolhendo?.trocar}`}
        aberto={!!escolhendo}
        papelInicial={escolhendo?.papel}
        jaNoLook={ids}
        aoEscolher={escolheu}
        aoFechar={() => setEscolhendo(null)}
      />
    </View>
  );
}

/** Armário em tela cheia para escolher uma peça (abre já filtrado no papel da peça tocada). */
function EscolherPeca({ aberto, papelInicial, jaNoLook, aoEscolher, aoFechar }: {
  aberto: boolean; papelInicial?: string; jaNoLook: number[];
  aoEscolher: (p: Peca) => void; aoFechar: () => void;
}) {
  const [pecas, setPecas] = useState<Peca[]>([]);
  const [vocab, setVocab] = useState<Vocabulario | null>(null);
  const [papel, setPapel] = useState<string | undefined>(papelInicial);

  useEffect(() => {
    if (!aberto) return;
    Promise.all([api.listar(), api.vocabulario()]).then(([l, v]) => { setPecas(l); setVocab(v); }).catch(() => {});
  }, [aberto]);

  const lista = useMemo(
    () => pecas.filter((p) => (!papel || p.papel === papel) && !jaNoLook.includes(p.id)),
    [pecas, papel, jaNoLook],
  );

  return (
    <Modal visible={aberto} animationType="slide" presentationStyle="pageSheet" onRequestClose={aoFechar}>
      <View style={{ flex: 1, backgroundColor: cor.fundo }}>
        <View style={st.topoModal}>
          <Text style={st.tituloModal}>Escolha a peça</Text>
          <Botao titulo="Fechar" tipo="texto" onPress={aoFechar} />
        </View>
        <ScrollView horizontal showsHorizontalScrollIndicator={false} style={{ flexGrow: 0, flexShrink: 0 }}
          contentContainerStyle={{ gap: 6, paddingHorizontal: 12, paddingBottom: 8 }}>
          <Chip texto="Todas" ativo={!papel} onPress={() => setPapel(undefined)} />
          {vocab && Object.entries(vocab.papel).map(([id, nome]) => (
            <Chip key={id} texto={nome} ativo={papel === id} onPress={() => setPapel(id)} />
          ))}
        </ScrollView>
        <FlatList
          data={lista}
          numColumns={3}
          keyExtractor={(p) => String(p.id)}
          contentContainerStyle={{ padding: 8 }}
          ListEmptyComponent={<Text style={st.vazio}>Nenhuma peça desse tipo no armário.</Text>}
          renderItem={({ item }) => (
            <Pressable style={{ width: '33.33%', padding: 4 }} onPress={() => aoEscolher(item)}>
              <FotoPeca peca={item} modoIA semAviso />
              <Text style={st.nome} numberOfLines={1}>{rotulo(item.tipo)}</Text>
            </Pressable>
          )}
        />
      </View>
    </Modal>
  );
}

const st = StyleSheet.create({
  palco: { flexDirection: 'row', justifyContent: 'center', alignItems: 'center', gap: 8,
    backgroundColor: cor.fundoSuave, borderRadius: 16, paddingVertical: 12 },
  tirar: { position: 'absolute', top: 6, right: 6, width: 26, height: 26, borderRadius: 13,
    backgroundColor: cor.texto, alignItems: 'center', justifyContent: 'center' },
  tirarTexto: { color: '#fff', fontSize: 13, fontWeight: '700' },
  trocar: { position: 'absolute', bottom: 6, alignSelf: 'center', fontSize: 11, color: '#fff', overflow: 'hidden',
    backgroundColor: cor.destaque, paddingHorizontal: 8, paddingVertical: 2, borderRadius: 999 },
  topoModal: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', padding: 16 },
  tituloModal: { fontSize: 18, fontWeight: '700', color: cor.texto },
  vazio: { padding: 24, textAlign: 'center', color: cor.textoSuave },
  nome: { fontSize: 12, color: cor.textoSuave, textAlign: 'center', marginTop: 2 },
});
