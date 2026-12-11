// No navegador (versão web, "Adicionar à Tela de Início" no iPhone) o Alert.alert do React Native não
// faz nada. Aqui ele vira os diálogos do próprio navegador: aviso simples ou "OK / Cancelar".
import { Alert, Platform, type AlertButton } from 'react-native';

if (Platform.OS === 'web') {
  Alert.alert = (titulo: string, mensagem?: string, botoes?: AlertButton[]) => {
    const texto = [titulo, mensagem].filter(Boolean).join('\n\n');
    const acoes = (botoes ?? []).filter((b) => b.style !== 'cancel');
    const cancelar = (botoes ?? []).find((b) => b.style === 'cancel');
    if (!acoes.length) {
      window.alert(texto);
      botoes?.[0]?.onPress?.();
      return;
    }
    // um botão de ação: OK/Cancelar; mais de um: pergunta um por um
    for (const b of acoes) {
      const pergunta = acoes.length > 1 ? `${texto}\n\n${b.text}?` : texto;
      if (window.confirm(pergunta)) {
        b.onPress?.();
        return;
      }
    }
    cancelar?.onPress?.();
  };
}
