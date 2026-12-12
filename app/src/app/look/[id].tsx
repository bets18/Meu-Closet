import { Image } from 'expo-image';
import { router, useFocusEffect, useLocalSearchParams } from 'expo-router';
import { useHeaderHeight } from 'expo-router/react-navigation';
import { useCallback, useRef, useState } from 'react';
import { ActivityIndicator, Alert, Platform, Pressable, ScrollView, StyleSheet, Text, TextInput, View } from 'react-native';

import { LookEmpilhado } from '@/components/look';
import { Botao } from '@/components/ui';
import { api, fonteFoto, type Look } from '@/lib/api';
import { rotulo } from '@/lib/rotulos';
import { cor } from '@/lib/tema';

// Look aprovado: a imagem no manequim (gerada em segundo plano) e as peças.
export default function VerLook() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const [look, setLook] = useState<Look | null>(null);
  const [erro, setErro] = useState('');
  const [ajustando, setAjustando] = useState(false);
  const [pedido, setPedido] = useState('');
  const [enviando, setEnviando] = useState(false);
  // trocar peças depois da imagem: a imagem continua a antiga até ela pedir uma nova
  const [editandoPecas, setEditandoPecas] = useState(false);
  const [pecasMudaram, setPecasMudaram] = useState(false);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const alturaCabecalho = useHeaderHeight();
  const topo = Platform.OS === 'ios' ? alturaCabecalho : 0;

  const carregar = useCallback(async () => {
    try {
      const l = await api.look(Number(id));
      setLook(l);
      setErro('');
      if (l.imagem_status === 'pendente') timer.current = setTimeout(carregar, 4000);
    } catch (e: any) {
      setErro(e.message);
    }
  }, [id]);

  useFocusEffect(useCallback(() => {
    carregar();
    return () => { if (timer.current) clearTimeout(timer.current); };
  }, [carregar]));

  function refazer() {
    Alert.alert('Gerar de novo?', 'Faz a imagem do zero (pose nova). A atual fica guardada nas versões. '
      + 'Gasta crédito do Gemini (uns US$ 0,04).', [
      { text: 'Cancelar', style: 'cancel' },
      { text: 'Gerar de novo', onPress: () => api.refazerImagemLook(Number(id)).then(carregar)
        .catch((e) => Alert.alert('Não deu', e.message)) },
    ]);
  }

  async function ajustar() {
    if (!pedido.trim()) return;
    setEnviando(true);
    try {
      await api.ajustarLook(Number(id), pedido.trim());
      setPedido('');
      setAjustando(false);
      carregar();
    } catch (e: any) {
      Alert.alert('Não deu', e.message);
    } finally {
      setEnviando(false);
    }
  }

  async function trocarPecas(ids: number[]) {
    try {
      setLook(await api.trocarPecasLook(Number(id), ids));
      if (look?.imagem_status === 'pronta' || look?.imagem_status === 'erro') setPecasMudaram(true);
    } catch (e: any) {
      Alert.alert('Não deu para trocar', e.message);
    }
  }

  function gerarComPecasNovas() {
    setEditandoPecas(false);
    api.refazerImagemLook(Number(id))
      .then(() => { setPecasMudaram(false); carregar(); })
      .catch((e) => Alert.alert('Não deu', e.message));
  }

  function usarVersao(imagem: number) {
    api.usarVersaoLook(Number(id), imagem).then(setLook).catch((e) => Alert.alert('Não deu', e.message));
  }

  if (!look) return <Text style={[st.sub, { padding: 24, marginTop: topo }]}>{erro || 'Carregando…'}</Text>;

  return (
    <ScrollView style={{ backgroundColor: cor.fundo }} contentContainerStyle={{ padding: 16, paddingTop: 16 + topo, gap: 12 }}>
      <Text style={st.nome}>{look.nome ?? 'Look'}</Text>
      {(look.pedido_texto || look.ocasiao || look.clima) && (
        <Text style={st.sub}>
          {[look.pedido_texto, look.ocasiao && rotulo(look.ocasiao), look.clima && rotulo(look.clima)].filter(Boolean).join(' · ')}
        </Text>
      )}

      {look.imagem_status === 'pronta' && look.imagem ? (
        <Image source={fonteFoto(look.imagem)} style={st.imagem} contentFit="cover" />
      ) : look.imagem_status === null ? (
        <View style={[st.semImagem, st.centro]}>
          <Text style={st.sub}>Este look ainda não foi vestido no manequim.</Text>
          <Botao titulo="Ver no manequim (US$ 0,04)" onPress={() => api.aprovarLook(look.id).then(carregar)
            .catch((e) => Alert.alert('Não deu', e.message))} />
        </View>
      ) : look.imagem_status === 'erro' ? (
        <View style={[st.imagem, st.centro]}>
          <Text style={st.sub}>A imagem deu erro: {look.imagem_erro}</Text>
          <Botao titulo="Tentar de novo" tipo="texto" onPress={() => api.aprovarLook(look.id).then(carregar)} />
        </View>
      ) : (
        <View style={[st.imagem, st.centro]}>
          <ActivityIndicator color={cor.destaque} />
          <Text style={st.sub}>
            {look.versoes.length ? 'Ajustando a imagem…' : 'Vestindo o manequim…'} (leva uns 30 segundos)
          </Text>
        </View>
      )}

      {pecasMudaram && look.imagem_status === 'pronta' && (
        <View style={st.aviso}>
          <Text style={st.avisoTexto}>Você trocou peças, mas a imagem ainda mostra as antigas.</Text>
          <Botao titulo="Gerar imagem com as peças novas (US$ 0,04)" onPress={gerarComPecasNovas} />
          <Text style={st.ajuda}>A imagem atual fica guardada nas versões.</Text>
        </View>
      )}

      {look.imagem_status === 'pronta' && !ajustando && !pecasMudaram && (
        <View style={{ flexDirection: 'row', gap: 8 }}>
          <Botao titulo="Ajustar" estilo={{ flex: 1 }} onPress={() => setAjustando(true)} />
          <Botao titulo="Gerar de novo" tipo="contorno" estilo={{ flex: 1 }} onPress={refazer} />
        </View>
      )}
      {look.imagem_status === 'pronta' && ajustando && (
        <View style={st.caixa}>
          <Text style={st.rotulo}>O que mudar?</Text>
          <Text style={st.ajuda}>Só isso muda, o resto fica igual. Dá para falar pelo microfone do teclado.</Text>
          <TextInput
            style={st.entrada}
            value={pedido}
            onChangeText={setPedido}
            placeholder="ex.: deixa a jaqueta aberta"
            placeholderTextColor={cor.textoSuave}
            multiline
            autoFocus
          />
          <View style={{ flexDirection: 'row', gap: 8 }}>
            <Botao titulo="Ajustar (US$ 0,04)" estilo={{ flex: 1 }} carregando={enviando}
              desativado={!pedido.trim()} onPress={ajustar} />
            <Botao titulo="Cancelar" tipo="texto" onPress={() => { setAjustando(false); setPedido(''); }} />
          </View>
        </View>
      )}

      {look.versoes.length > 1 && (
        <>
          <Text style={st.rotulo}>Versões (toque para voltar a uma)</Text>
          <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={{ gap: 8 }}>
            {look.versoes.map((v, n) => (
              <Pressable key={v.id} onPress={() => !v.atual && look.imagem_status !== 'pendente' && usarVersao(v.id)}
                style={{ width: 84, gap: 4 }}>
                <Image source={fonteFoto(v.arquivo)} contentFit="cover"
                  style={[st.miniatura, !!v.atual && st.miniaturaAtual]} />
                <Text style={st.legenda} numberOfLines={2}>
                  {v.atual ? 'atual · ' : ''}{v.ajuste_texto ?? (n === 0 ? 'primeira' : 'gerada de novo')}
                </Text>
              </Pressable>
            ))}
          </ScrollView>
        </>
      )}

      {look.usado_hoje ? (
        <Botao titulo="Usei hoje ✓ (tocar para desfazer)" tipo="texto"
          onPress={() => api.desfazerUseiLook(look.id).then(setLook).catch((e) => Alert.alert('Não deu', e.message))} />
      ) : (
        <Botao titulo="Usei hoje" tipo="contorno"
          onPress={() => api.useiLook(look.id).then(setLook).catch((e) => Alert.alert('Não deu', e.message))} />
      )}
      {look.usos > 0 && (
        <Text style={st.sub}>Usado {look.usos} {look.usos === 1 ? 'vez' : 'vezes'}{look.ultimo_uso ? ` · última em ${look.ultimo_uso.split('-').reverse().join('/')}` : ''}</Text>
      )}
      <Botao titulo="Meu manequim" tipo="texto" onPress={() => router.push('/manequim')} />
      {!!look.dica && <Text style={st.dica}>{look.dica}</Text>}
      <View style={st.cabeca}>
        <Text style={[st.rotulo, { flex: 1 }]}>Peças</Text>
        {look.imagem_status !== 'pendente' && (
          <Pressable hitSlop={10} onPress={() => setEditandoPecas(!editandoPecas)} role="button"
            aria-label={editandoPecas ? 'Terminar de trocar peças' : 'Trocar peças deste look'}
            style={[st.caneta, editandoPecas && { backgroundColor: cor.destaque }]}>
            <Text style={[st.canetaTexto, editandoPecas && { color: '#fff' }]}>{editandoPecas ? 'Pronto' : '✎ Trocar'}</Text>
          </Pressable>
        )}
      </View>
      {editandoPecas && <Text style={st.ajuda}>Toque numa peça para trocar, no ✕ para tirar.</Text>}
      <LookEmpilhado pecas={look.pecas} largura={85} editando={editandoPecas} aoTrocar={trocarPecas} />
      {/* o aviso lá em cima fica fora da tela enquanto ela troca aqui embaixo */}
      {pecasMudaram && look.imagem_status === 'pronta' && (
        <Botao titulo="Gerar imagem com as peças novas (US$ 0,04)" onPress={gerarComPecasNovas} />
      )}
    </ScrollView>
  );
}

const st = StyleSheet.create({
  nome: { fontSize: 22, fontWeight: '700', color: cor.texto },
  sub: { fontSize: 13, color: cor.textoSuave, textAlign: 'center' },
  dica: { fontSize: 15, color: cor.texto },
  rotulo: { fontSize: 14, fontWeight: '600', color: cor.texto },
  imagem: { width: '100%', aspectRatio: 3 / 4, borderRadius: 16, backgroundColor: cor.fundoFoto },
  centro: { alignItems: 'center', justifyContent: 'center', gap: 8, padding: 16 },
  semImagem: { borderRadius: 16, backgroundColor: cor.fundoSuave },
  caixa: { gap: 8, padding: 12, borderRadius: 14, backgroundColor: cor.fundoSuave },
  ajuda: { fontSize: 13, color: cor.textoSuave },
  entrada: { minHeight: 70, borderRadius: 10, padding: 10, fontSize: 16, color: cor.texto,
    backgroundColor: cor.fundo, textAlignVertical: 'top' },
  cabeca: { flexDirection: 'row', alignItems: 'center', gap: 8 },
  caneta: { minHeight: 40, paddingHorizontal: 14, borderRadius: 20, backgroundColor: cor.fundoSuave,
    alignItems: 'center', justifyContent: 'center' },
  canetaTexto: { fontSize: 15, color: cor.destaque, fontWeight: '600' },
  aviso: { gap: 8, padding: 12, borderRadius: 14, backgroundColor: '#FFF4E5' },
  avisoTexto: { fontSize: 14, color: '#8A4B00', fontWeight: '600' },
  miniatura: { width: 84, aspectRatio: 3 / 4, borderRadius: 10, backgroundColor: cor.fundoFoto,
    borderWidth: 2, borderColor: 'transparent' },
  miniaturaAtual: { borderColor: cor.destaque },
  legenda: { fontSize: 11, color: cor.textoSuave, textAlign: 'center' },
});
